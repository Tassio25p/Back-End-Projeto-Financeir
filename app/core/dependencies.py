from typing import Optional
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.database import get_db
from app.core.security import verificar_token
from app.repositories.usuario_repository import UsuarioRepository
from app.models.usuario_model import Usuario


# HTTPBearer opcional para compatibilidade e Swagger UI
bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db)
) -> Usuario:
    """
    Retorna o usuário autenticado a partir do cookie HttpOnly 'access_token'
    ou do header 'Authorization: Bearer <token>'.
    """

    erro_credenciais = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Não foi possível validar as credenciais.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    # 1. Tenta extrair o token do cookie HttpOnly
    token = request.cookies.get("access_token")

    # 2. Fallback: se não houver cookie, tenta pegar do Header Authorization Bearer
    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.split(" ")[1]
        elif credentials:
            token = credentials.credentials

    if not token:
        raise erro_credenciais

    payload = verificar_token(token)

    if payload is None:
        raise erro_credenciais

    usuario_id = payload.get("sub")

    if usuario_id is None:
        raise erro_credenciais

    try:
        usuario_id = int(usuario_id)
    except ValueError:
        raise erro_credenciais

    usuario = UsuarioRepository.buscar_por_id(db, usuario_id)

    if usuario is None:
        raise erro_credenciais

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