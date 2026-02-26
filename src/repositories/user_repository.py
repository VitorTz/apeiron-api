from fastapi.exceptions import HTTPException
from fastapi import status
from src.schemas.user import UserCreate, UserResponse, LoginIdentifier
from src.core.argon import get_password_hash, verify_password
from src.util import generate_cosmic_id
from typing import Optional
import asyncpg


USER_RESPONSE_COLUMNS = """
    u.id,
    u.username,
    u.email,
    u.birth_date,
    u.status,
    u.gravity,
    u.is_active,
    u.created_at,
    u.updated_at
"""

USER_RESPONSE_COLUMNS_WITHOUT_SUFFIX = """
    id,
    username,
    email,
    birth_date,
    status,
    gravity,
    is_active,
    created_at,
    updated_at
"""

    
async def get_user_by_id(conn: asyncpg.Connection, user_id: str) -> UserResponse:
    row = await conn.fetchrow(
        f"""
            SELECT
                {USER_RESPONSE_COLUMNS}
            FROM
                users u
            WHERE
                u.id = $1
                AND u.is_active = TRUE
        """,
        user_id
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciais inválidas."
        )
    
    return UserResponse(**row)


async def user_signup(conn: asyncpg.Connection, user: UserCreate, user_status: str = "HOLOGRAM") -> Optional[dict]:
    """
    Executes the 'Simultaneous Genesis': 
    1. Creates the User (Soul).
    2. Materializes Personas in all 13 Universes (Body).
    3. Opens the Financial Vault (Assets).
    
    All within a single atomic DB transaction.
    """
    hashed_pw = get_password_hash(user.password)
            
    query = """
        WITH new_entity AS (
            -- Step 1: The Soul
            INSERT INTO users (
                id,
                username, 
                email, 
                password_hash, 
                birth_date, 
                status
            )
            VALUES 
                ($1, $2, $3, $4, $5, $6)
            RETURNING 
                id, 
                username, 
                email, 
                status, 
                birth_date, 
                created_at
        ),
        cosmic_expansion AS (
            -- Step 2: The Multi-Dimensional Bodies
            INSERT INTO personas (
                user_id, 
                universe_id, 
                nickname, 
                role                    
            )
            SELECT 
                (SELECT id FROM new_entity), -- Links to the new User UUID
                u.id,                        -- Iterates over all Universes
                (SELECT username FROM new_entity), -- Inherits Global Username
                'WANDERER'                   -- Default Rank
            FROM 
                universes u
            RETURNING 
                id
        ),
        financial_genesis AS (
            -- Step 3: The Vault (Dark Matter Ledger)
            INSERT INTO accounts (
                user_id,
                type,
                balance
            )
            SELECT
                (SELECT id FROM new_entity), -- Links to the new User UUID
                'USER',                      -- Account Type
                0                            -- Start with Zero Dark Matter
            -- No need to pass ID, database generates UUIDv7 automatically
            RETURNING id
        )
        -- Final Return: We only need the User data for the API response
        SELECT 
            * 
        FROM
            new_entity;
    """
    
    try:
        row = await conn.fetchrow(
            query, 
            generate_cosmic_id(),
            user.username, 
            user.email, 
            hashed_pw, 
            user.birth_date,
            user_status
        )
        
        if row:
            return dict(row)
        return None

    except asyncpg.UniqueViolationError as e:
        # Translating Database Constraints to Human Logic
        if "users_username_key" in e.constraint_name:
            raise ValueError("Este nome cósmico já está ocupado por outra entidade.")
        elif "users_email_key" in e.constraint_name:
            raise ValueError("Esta frequência de email já está registrada no cosmos.")
        elif "unique_user_per_universe" in e.constraint_name:
            raise ValueError("Paradoxo temporal: A persona já existe neste universo.")
        raise e
    except Exception as e:
        print(f"[CRITICAL GENESIS ERROR] {e}")
        # In production, log this to Sentry/Datadog
        raise e
    
    
async def user_login(conn: asyncpg.Connection, identifier: LoginIdentifier) -> UserResponse:
    row = await conn.fetchrow(
        f"""
            SELECT
                {USER_RESPONSE_COLUMNS}, 
                u.password_hash
            FROM
                users u
            WHERE
                email = $1 
                OR username = $1
        """,
        identifier.identifier.strip()
    )
    
    if not row:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciais inválidas."
        )
    
    if not row["is_active"]:        
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Conta inativa ou banida."
        )
    
    if not verify_password(
        identifier.password.strip(),
        row['password_hash']
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciais inválidas."
        )
    
    return UserResponse(**row)