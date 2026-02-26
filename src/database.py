from dotenv import load_dotenv
import asyncpg
import os


load_dotenv()


class Database:
    
    def __init__(self):
        self.pool: asyncpg.Pool | None = None

    async def connect(self):
        """Inicializa o Pool de conexões na subida da API"""
        print("[DB] [INFO] Inicializando Pool de Conexões...")
        try:
            self.pool = await asyncpg.create_pool(
                dsn=os.getenv("DATABASE_URL"),
                min_size=5,
                max_size=50,
                command_timeout=30,
                max_inactive_connection_lifetime=300,
                statement_cache_size=0
            )
            print("[DB] [INFO] Conexão com Banco de Dados estabelecida.")
        except Exception as e:
            print(f"[DB] [CRITICAL] Falha ao conectar: {e}")
            raise e    

    async def disconnect(self):
        """Fecha o Pool graciosamente"""
        if self.pool:
            await self.pool.close()
            print("[DB] [INFO] Conexões encerradas.")


db = Database()


async def get_db_connection():
    if not db.pool:
        raise RuntimeError("Database pool not initialized")
    
    async with db.pool.acquire() as conn:
        yield conn