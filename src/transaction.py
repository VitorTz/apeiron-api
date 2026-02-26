from src.exceptions import DatabaseError
from contextlib import asynccontextmanager
from fastapi import HTTPException, status
import asyncpg


ERROR_MAP = {
    "users_email_key": "Email já cadastrado.",
    "users_cpf_key": "CPF já cadastrado.",
    "wallets_balance_check": "Saldo insuficiente de Matéria Escura.",
    # ... adicione suas constraints aqui
}

class TransactionManager:
    """
    Gerencia transações ACID.
    Se der erro dentro do bloco 'async with', ele faz ROLLBACK automático.
    Se tudo der certo, ele faz COMMIT automático.
    """
    def __init__(self, conn: asyncpg.Connection):
        self.conn = conn
        self.transaction = None

    async def __aenter__(self):
        self.transaction = self.conn.transaction()
        await self.transaction.start()
        return self.conn

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if exc_type:
            # Houve erro no código Python, faz rollback
            await self.transaction.rollback()
            await self._handle_postgres_error(exc_val)
        else:
            # Sucesso total, faz commit
            try:
                await self.transaction.commit()
            except Exception as e:
                await self._handle_postgres_error(e)

    async def _handle_postgres_error(self, e):
        """Traduz erros do Postgres para HTTP Exceptions legíveis"""
        if isinstance(e, asyncpg.UniqueViolationError):
            detail = ERROR_MAP.get(e.constraint_name, "Conflito de dados únicos.")
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)
        
        elif isinstance(e, asyncpg.CheckViolationError):
            detail = ERROR_MAP.get(e.constraint_name, "Violação de regra de negócio.")
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)
        
        elif isinstance(e, asyncpg.ForeignKeyViolationError):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Recurso relacionado não encontrado.")
            
        elif isinstance(e, HTTPException):
            raise e  # Repassa erros que já tratamos na lógica
            
        else:
            print(f"[DB ERROR] {str(e)}") # Log interno
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, 
                detail="Erro interno no banco de dados."
            )