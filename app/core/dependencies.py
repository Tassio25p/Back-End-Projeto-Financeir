from typing import Optional
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.core.security import verificar_token
from app.repositories.usuario_repository import UsuarioRepository
from app.models.usuario_model import Usuario


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)


def get_current_user(
    token: Optional[str] = Depends(oauth2_scheme),
    request: Request = None,
    db: Session = Depends(get_db)
) -> Usuario:
    """
    Retorna o usuário autenticado priorizando o cookie HttpOnly 'access_token',
    com fallback opcional para o header 'Authorization: Bearer <token>'.
    """

    jwt_token = request.cookies.get("access_token") if request else None

    if not jwt_token:
        jwt_token = token

    if not jwt_token and request:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            jwt_token = auth_header.split(" ")[1]

    if not jwt_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Não foi possível validar as credenciais.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = verificar_token(jwt_token)

    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Não foi possível validar as credenciais.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    usuario_id_raw = payload.get("sub")

    if usuario_id_raw is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Não foi possível validar as credenciais.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        usuario_id = int(usuario_id_raw)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Não foi possível validar as credenciais.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    usuario = UsuarioRepository.buscar_por_id(db, usuario_id)

    if usuario is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Não foi possível validar as credenciais.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return usuario



def get_current_active_user(
    usuario: Usuario = Depends(get_current_user)
) -> Usuario:
    """
    Retorna apenas usuários ativos.
    """

    if not usuario.ativo:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Usuário inativo."
        )

    return usuario


def require_verified_email(
    usuario: Usuario = Depends(get_current_active_user)
) -> Usuario:
    """
    Exige que o usuário esteja ativo e com e-mail verificado.
    """

    if not usuario.email_verificado:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="E-mail ainda não verificado."
        )

    return usuario