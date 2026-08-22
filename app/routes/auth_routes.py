from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.database import get_db
from app.schemas.usuario_schema import UsuarioCreate, UsuarioResponse
from app.schemas.auth_schema import (
    LoginRequest,
    TokenResponse,
    ForgotPasswordRequest,
    VerifyPinRequest,
    ResetPasswordRequest,
    GoogleLoginRequest
)
from app.services.auth_service import AuthService
from app.services.password_recovery_service import PasswordRecoveryService


limiter = Limiter(key_func=get_remote_address)

router = APIRouter(
    prefix="/auth",
    tags=["Autenticação"]
)


@router.post("/register", response_model=UsuarioResponse)
@limiter.limit("10/minute")
def registrar_usuario(
    request: Request,
    dados: UsuarioCreate,
    db: Session = Depends(get_db)
):
    """
    Rota para cadastrar um novo usuário.
    """
    return AuthService.registrar(db, dados)


@router.post("/login", response_model=TokenResponse)
@limiter.limit("15/minute")
def login_usuario(
    request: Request,
    response: Response,
    dados: LoginRequest,
    db: Session = Depends(get_db)
):
    """
    Rota para login do usuário.
    Grava o token JWT em um cookie HttpOnly seguro e cross-site (SameSite=None; Secure).
    """
    resultado = AuthService.login(db, dados)
    token = resultado["access_token"]

    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        samesite="none",
        secure=True,
        max_age=60 * 60 * 24 * 7,  # 7 dias
        path="/"
    )

    return resultado


@router.post("/google", response_model=TokenResponse)
@limiter.limit("15/minute")
def login_com_google(
    request: Request,
    response: Response,
    dados: GoogleLoginRequest,
    db: Session = Depends(get_db)
):
    """
    Rota para login/cadastro via Google OAuth 2.0.
    Grava o token JWT em um cookie HttpOnly seguro e cross-site (SameSite=None; Secure).
    """
    resultado = AuthService.login_com_google(db, dados.credential)
    token = resultado["access_token"]

    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        samesite="none",
        secure=True,
        max_age=60 * 60 * 24 * 7,  # 7 dias
        path="/"
    )

    return resultado


@router.post("/logout")
def logout_usuario(response: Response):
    """
    Encerra a sessão removendo o cookie HttpOnly access_token.
    """
    response.delete_cookie(
        key="access_token",
        path="/",
        samesite="none",
        secure=True
    )
    return {"mensagem": "Logout realizado com sucesso."}





@router.post("/forgot-password")
@limiter.limit("5/minute")
def solicitar_recuperacao_senha(
    request: Request,
    dados: ForgotPasswordRequest,
    db: Session = Depends(get_db)
):
    """
    Solicita recuperação de senha.
    """
    return PasswordRecoveryService.solicitar_recuperacao(db, dados)


@router.post("/verify-pin")
@limiter.limit("10/minute")
def verificar_pin_recuperacao(
    request: Request,
    dados: VerifyPinRequest,
    db: Session = Depends(get_db)
):
    """
    Verifica se o PIN informado está correto.
    """
    return PasswordRecoveryService.verificar_pin(db, dados)


@router.post("/reset-password")
@limiter.limit("5/minute")
def redefinir_senha(
    request: Request,
    dados: ResetPasswordRequest,
    db: Session = Depends(get_db)
):
    """
    Redefine a senha usando o PIN recebido por e-mail.
    """
    return PasswordRecoveryService.redefinir_senha(db, dados)