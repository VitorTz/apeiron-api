from src.schemas.token import RefreshToken, SessionResponse
from src.database import db
from asyncpg import Connection
from typing import Optional, Any
from datetime import datetime


async def get_refresh_token_by_id(conn: Connection, token_id: str) -> Optional[RefreshToken]:
    row = await conn.fetchrow(
        """
            SELECT 
                * 
            FROM 
                refresh_tokens 
            WHERE 
                id = $1 
                AND revoked = FALSE;
        """, 
        token_id
    )
    return RefreshToken(**row) if row else None


async def revoke_token_by_family(conn: Connection, family_id: str) -> None:
    await conn.execute(
        """
            UPDATE 
                refresh_tokens
            SET
                revoked = TRUE
            WHERE
                family_id = $1;
        """,
        family_id
    )
    
    
async def task_revoke_token_by_family(family_id: str) -> None:
    pool = db.pool
    try:
        async with pool.acquire() as conn:
            await conn.execute(
                """
                    UPDATE 
                        refresh_tokens
                    SET
                        revoked = TRUE
                    WHERE
                        family_id = $1;
                """,
                family_id
            )
    except Exception as e:
        # In production, log this to Sentry/Datadog
        print(f"[BG_TASK_ERROR] Cosmic token rotation failed: {e}")
    
    
async def create_token_family(
    conn: Connection, 
    token_id: str, 
    user_id: str,
    expires_at: datetime,
    family_id: str
) -> None:
    await conn.execute(
        """
            INSERT INTO refresh_tokens (
                id,
                user_id,
                expires_at,
                family_id
            )
            VALUES
                ($1, $2, $3, $4)            
        """,
        token_id,
        user_id,
        expires_at,
        family_id
    )
    
async def process_token_rotation_bg(
    old_family_id: str | None,
    new_token_id: str,
    user_id: str,
    expires_at: datetime,
    new_family_id: str
):
    """
    Background worker that handles DB operations for tokens in a SINGLE round-trip.
    Utilizes PostgreSQL CTEs (WITH clause) to execute an UPDATE and an INSERT atomically.
    """
    # Assuming db.pool is accessible in your actual scope
    pool = db.pool 
    
    query = """
        WITH revoke_old_family AS (
            UPDATE 
                refresh_tokens
            SET 
                revoked = TRUE
            WHERE 
                family_id = $1 
                -- Safeguard: If $1 is NULL, this resolves to false and updates 0 rows
                AND $1 IS NOT NULL 
        )
        INSERT INTO refresh_tokens (
            id, 
            user_id, 
            expires_at, 
            family_id
        )
        VALUES 
            ($2, $3, $4, $5);
    """
    
    try:
        async with pool.acquire() as conn:
            await conn.execute(
                query,
                old_family_id,
                new_token_id,
                user_id,
                expires_at,
                new_family_id
            )
            
    except Exception as e:
        # In production, log this to Sentry/Datadog
        print(f"[BG_TASK_ERROR] Cosmic token rotation failed: {e}")
        
        
async def revoke_old_refresh_token(token_id: str) -> None:
    pool = db.pool
    try:
        async with pool.acquire() as conn:
            await conn.execute(
                "UPDATE refresh_tokens SET revoked = TRUE WHERE id = $1;", 
                token_id
            )
    except Exception as e:
        # In production, log this to Sentry/Datadog
        print(f"[BG_TASK_ERROR] Token rotation failed: {e}")
        
        
        
async def delete_unused_users_tokens(conn: Connection) -> dict[str, Any]:
    """
    Sweeps the database for dead tokens (revoked or expired) 
    and returns a detailed cosmic report of the deletion.
    """
    query = """
        DELETE FROM 
            refresh_tokens 
        WHERE 
            revoked = TRUE 
            OR expires_at < NOW()
        RETURNING 
            id, 
            revoked, 
            expires_at
    """
    
    # fetch() executes the query and retrieves the returning rows
    deleted_rows = await conn.fetch(query)
    
    # Initialize the report dictionary
    report = {
        "total_deleted": len(deleted_rows),
        "revoked_count": 0,
        "expired_count": 0
    }
    
    # Process the returned data to populate the report metrics
    for row in deleted_rows:
        if row["revoked"]:
            report["revoked_count"] += 1
        else:
            report["expired_count"] += 1
            
    return report


async def get_active_sessions_by_user(conn: Connection, user_id: str) -> list[dict]:
    """
    Retrieves all living sessions for a specific entity.
    We group by family_id to represent a single 'device' or 'login instance'.
    """
    query = """
        SELECT 
            family_id,
            MIN(created_at) AS session_started_at,
            MAX(expires_at) AS expires_at
        FROM 
            refresh_tokens
        WHERE 
            user_id = $1 
            AND revoked = FALSE 
            AND expires_at > NOW()
        GROUP BY 
            family_id
        ORDER BY 
            session_started_at DESC;
    """
    rows = await conn.fetch(query, user_id)
    return [dict(row) for row in rows]


async def revoke_all_other_sessions(conn: Connection, user_id: str, current_family_id: str) -> None:
    """
    The Panic Button. Severs all connections except the one the user is currently holding.
    """
    query = """
        UPDATE 
            refresh_tokens
        SET 
            revoked = TRUE
        WHERE 
            user_id = $1 
            AND family_id != $2
            AND revoked = FALSE;
    """
    await conn.execute(query, user_id, current_family_id)
    
    
async def revoke_session_by_family(conn: Connection, user_id: str, family_id: str) -> None:
    """
    Severs the connection of a specific device.
    We require user_id to prevent a user from revoking someone else's session.
    """
    query = """
        UPDATE 
            refresh_tokens
        SET 
            revoked = TRUE
        WHERE 
            family_id = $1 
            AND user_id = $2
            AND revoked = FALSE;
    """
    await conn.execute(query, family_id, user_id)