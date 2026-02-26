import os
import asyncio
from datetime import datetime
from getpass import getpass
from dotenv import load_dotenv
import asyncpg
from src.schemas.user import UserCreate
from src.repositories import user_repository

load_dotenv()

pool = None

async def create_pool():
    global pool
    
    # 1. Connect to the void (Database)
    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        print("[ERRO CRÍTICO] DATABASE_URL não está configurada no ambiente.")
        return

    print("Abrindo buraco de minhoca para o banco de dados...")
    
    # FIX: asyncpg.create_pool is an awaitable coroutine. It must be awaited.
    pool = await asyncpg.create_pool(
        dsn=db_url,
        min_size=3,
        max_size=10,
        command_timeout=30,
        max_inactive_connection_lifetime=120
    )

async def close_pool():
    global pool
    # Safely close the pool only if it was successfully initialized
    if pool:
        await pool.close()

async def get_db_connection():
    global pool
    if not pool:
        raise RuntimeError("Pool do banco de dados não inicializado.")
    
    async with pool.acquire() as conn:
        yield conn

def get_user_create() -> UserCreate:
    # 2. Gather input securely from the terminal
    print("=== APEIRON: FORJA CELESTIAL ===")
    username = input("Digite o nome cósmico: ")
    email = input("Digite o email mestre: ")
    password = getpass("Digite a senha absoluta (oculta): ")
    
    # For the Demiurge, birth date is symbolic, but required by schema
    birth_date_str = input("Digite a data de nascimento (DD-MM-YYYY) [Padrão: 01-01-2000]: ")
    if not birth_date_str:
        birth_date_str = "01-01-2000"    

    # FIX: Parse the string securely using strptime to match the DD-MM-YYYY format
    try:
        parsed_date = datetime.strptime(birth_date_str, "%d-%m-%Y").date()
    except ValueError:
        print("[ERRO] Formato de data inválido. O cosmos exige DD-MM-YYYY.")
        exit(1)

    # 3. Build the validation schema
    user_data = UserCreate(
        username=username,
        email=email,
        password=password,
        birth_date=parsed_date
    )    
    return user_data

async def bootstrap_celestial():
    global pool
    """
    Command Line Interface (CLI) to forge the initial CELESTIAL entity.
    This script bypasses the public API entirely for security reasons.
    """
    user_data = get_user_create()

    # Initialize the database connection
    await create_pool()    
    
    if not pool:
        return

    try:
        async with pool.acquire() as conn:
            # Begin the simultaneous genesis transaction
            celestial_entity = await user_repository.user_signup(
                conn,
                user_data,
                user_status="CELESTIAL"
            )            
            
            if celestial_entity:
                print(f"SUCESSO: A entidade CELESTIAL '{celestial_entity['username']}' descendeu com sucesso.")
            else:
                print("FALHA: O universo rejeitou a gênese.")
                
    except Exception as e:
        print(f"ERRO CRÍTICO durante a expansão cósmica: {e}")
        
    finally:
        await close_pool()
        print("Buraco de minhoca fechado.")

if __name__ == "__main__":
    # Execute the asynchronous forging process
    asyncio.run(bootstrap_celestial())