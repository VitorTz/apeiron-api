from fastapi import APIRouter, Depends, status
from src.core.security import require_celestial_access
from src.database import get_db_connection
from asyncpg import Connection
from src.repositories import token_repository


router = APIRouter(dependencies=[Depends(require_celestial_access)])


@router.get("/users")
async def get_users_info():
    pass


@router.delete("/user-tokens", status_code=status.HTTP_200_OK, response_model=dict)
async def delete_unused_user_tokens(
    conn: Connection = Depends(get_db_connection)
):
    return await token_repository.delete_unused_users_tokens(conn)