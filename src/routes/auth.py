from fastapi import APIRouter, Depends, Cookie, status, Response, BackgroundTasks
from fastapi.exceptions import HTTPException
from src.database import get_db_connection
from asyncpg import Connection
from typing import Optional
from src.schemas.user import UserResponse, UserCreate, LoginIdentifier
from src.schemas.token import RefreshTokenCreate, AccessTokenCreate, SessionResponse
from src.core import security
from src.repositories import user_repository
from src.repositories import token_repository
from src.dependencies.jwt import (
    extract_jwt_token, 
    create_jwt_access_token, 
    create_jwt_refresh_token, 
    extract_user_from_jwt_access_token,
    calculate_token_ttl,
    extract_jwt_refresh_token_family_id
)


router = APIRouter()


@router.get("/me", status_code=status.HTTP_200_OK, response_model=UserResponse)
async def get_me(
    access_token: Optional[str] = Cookie(default=None),
    conn: Connection = Depends(get_db_connection)
):
    return await extract_user_from_jwt_access_token(conn, access_token)


@router.get("/pulse", status_code=status.HTTP_200_OK)
async def check_session_pulse(
    access_token: Optional[str] = Cookie(default=None),
    refresh_token: Optional[str] = Cookie(default=None)
):
    """
    Retorna o tempo de vida restante (TTL) dos tokens em segundos.
    Útil para o Frontend decidir quando disparar o refresh silencioso.
    """
    return {
        "access_token_ttl": calculate_token_ttl(access_token),
        "refresh_token_ttl": calculate_token_ttl(refresh_token),
        "status": "active" if calculate_token_ttl(refresh_token) > 0 else "expired"
    }
    

@router.post("/login", status_code=status.HTTP_200_OK, response_model=UserResponse)
async def login(
    identifier: LoginIdentifier,
    response: Response,
    background_tasks: BackgroundTasks,
    conn: Connection = Depends(get_db_connection),
    refresh_token: Optional[str] = Cookie(default=None)
):
    user: UserResponse = await user_repository.user_login(conn, identifier)
    
    old_family_id = None
    if refresh_token:
        try:
            jwt_refresh_token: dict = extract_jwt_token(refresh_token)        
            old_family_id = jwt_refresh_token.get('family_id')
        except Exception:
            pass
    
    new_access_token: AccessTokenCreate = create_jwt_access_token(user.id, user.status)
    new_refresh_token: RefreshTokenCreate = create_jwt_refresh_token(user.id)
    
    background_tasks.add_task(
        token_repository.process_token_rotation_bg,
        old_family_id=old_family_id,
        new_token_id=new_refresh_token.token_id,
        user_id=user.id,
        expires_at=new_refresh_token.expires_at,
        new_family_id=new_refresh_token.family_id
    )
    
    security.set_session_token_cookie(
        response, 
        new_access_token.jwt_token,
        new_access_token.expires_at,
        new_refresh_token.jwt_token,
        new_refresh_token.expires_at
    )
    
    return user


@router.post("/signup", status_code=status.HTTP_204_NO_CONTENT)
async def create_user(payload: UserCreate, conn: Connection = Depends(get_db_connection)):
    user_repository.user_signup(conn, payload)
    
    
@router.post("/refresh", status_code=status.HTTP_200_OK, response_model=UserResponse)
async def refresh(
    response: Response,
    background_tasks: BackgroundTasks,
    conn: Connection = Depends(get_db_connection),
    refresh_token: Optional[str] = Cookie(default=None)
):
    token_data: dict = extract_jwt_token(refresh_token)
    if token_data.get('type') != 'refresh':
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciais inválidas."
        )
    
    family_id: str = token_data.get('family_id')
    user_id: str = token_data.get('user_id')
    
    if not family_id or not user_id:        
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciais inválidas."
        )
        
    user: UserResponse = await user_repository.get_user_by_id(conn, user_id)
    new_access_token: AccessTokenCreate = create_jwt_access_token(user.id, user.status)
    new_refresh_token: RefreshTokenCreate = create_jwt_refresh_token(user.id, family_id)
    
    background_tasks.add_task(
        token_repository.process_token_rotation_bg,
        old_family_id=family_id,
        new_token_id=new_refresh_token.token_id,
        user_id=user.id,
        expires_at=new_refresh_token.expires_at,
        new_family_id=new_refresh_token.family_id
    )
    
    security.set_session_token_cookie(
        response, 
        new_access_token.jwt_token,
        new_access_token.expires_at,
        new_refresh_token.jwt_token,
        new_refresh_token.expires_at
    )
    
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response,
    background_tasks: BackgroundTasks,
    refresh_token: Optional[str] = Cookie(default=None)
):
    try:
        token_family_id: str = extract_jwt_refresh_token_family_id(refresh_token)    
    except Exception:
        pass
    else:
        background_tasks.add_task(
            token_repository.task_revoke_token_by_family,
            family_id=token_family_id
        )
        
    security.unset_session_token_cookie(response)


@router.get("/sessions", status_code=status.HTTP_200_OK, response_model=list[SessionResponse])
async def get_active_sessions(
    conn: Connection = Depends(get_db_connection),
    access_token: Optional[str] = Cookie(default=None),
    refresh_token: Optional[str] = Cookie(default=None)
):
    """
    Lists all active dimensions (sessions/devices) where the entity is currently materialized.
    """
    # 1. Identify the user
    user = await extract_user_from_jwt_access_token(conn, access_token)
    
    # 2. Identify the current device to flag it in the UI
    current_family_id = None
    if refresh_token:
        try:
            token_data = extract_jwt_token(refresh_token)
            current_family_id = token_data.get('family_id')
        except Exception:
            pass
            
    # 3. Fetch data from the void
    active_sessions = await token_repository.get_active_sessions_by_user(conn, user.id)
    
    # 4. Format the response
    response_data = []
    for session in active_sessions:
        is_current = str(session['family_id']) == str(current_family_id)
        session_data = SessionResponse(
            family_id=session['family_id'],
            session_started_at=session['session_started_at'],
            expires_at=session['expires_at'],
            is_current_session=is_current
        )
        response_data.append(session_data)
        
    return response_data


@router.delete("/sessions/revoke-all", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_all_other_sessions(
    conn: Connection = Depends(get_db_connection),
    access_token: Optional[str] = Cookie(default=None),
    refresh_token: Optional[str] = Cookie(default=None)
):
    """
    The Panic Button. Cuts all tethers to the cosmos except the current one.
    """
    user = await extract_user_from_jwt_access_token(conn, access_token)
    
    current_family_id = None
    if refresh_token:
        try:
            token_data = extract_jwt_token(refresh_token)
            current_family_id = token_data.get('family_id')
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Unable to verify current session integrity."
            )
            
    # Executed synchronously to guarantee the purge before responding
    await token_repository.revoke_all_other_sessions(conn, user.id, current_family_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/sessions/{family_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_specific_session(
    family_id: str,
    conn: Connection = Depends(get_db_connection),
    access_token: Optional[str] = Cookie(default=None)
):
    """
    Severs a specific tether to the cosmos (Logs out a remote device).
    """
    user = await extract_user_from_jwt_access_token(conn, access_token)
    
    await token_repository.revoke_session_by_family(conn, user.id, family_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)