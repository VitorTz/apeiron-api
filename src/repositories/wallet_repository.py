import asyncpg


class WalletRepository:
    def __init__(self, conn: asyncpg.Connection):
        self.conn = conn

    async def transfer_dark_matter(self, sender_id: str, receiver_id: str, amount: int):
        # SQL Puro e Otimizado
        # Usamos Common Table Expressions (CTE) para fazer tudo em 1 comando só (Atômico)
        query = """
        WITH sender_deduct AS (
            UPDATE 
                wallets 
            SET 
                balance = balance - $1 
            WHERE 
                user_id = $2 
            RETURNING 
                id, balance
        ),
        receiver_add AS (
            UPDATE 
                wallets 
            SET 
                balance = balance + $1 
            WHERE 
                user_id = $3
            RETURNING 
                id
        )
        SELECT 
            (SELECT balance FROM sender_deduct) as new_sender_balance,
            (SELECT id FROM receiver_add) as receiver_wallet_exists
        """
        
        row = await self.conn.fetchrow(query, amount, sender_id, receiver_id)
        
        if not row['receiver_wallet_exists']:
            raise asyncpg.ForeignKeyViolationError("Carteira de destino não encontrada", constraint_name="fk_receiver")
            
        return row['new_sender_balance']