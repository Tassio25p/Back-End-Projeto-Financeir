from fastapi import Response

from app.config import settings


def definir_cookie_sessao(response: Response, token: str) -> None:
    """Grava o cookie HttpOnly de sessão com TTL e flag Secure alinhados ao ambiente."""
    # Mantemos SameSite=Lax e Path=/ para compatibilidade com proxy reverso (/api) em localhost e produção.
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
        max_age=settings.COOKIE_MAX_AGE,
        path="/",
    )


def remover_cookie_sessao(response: Response) -> None:
    """Remove o cookie HttpOnly de sessão utilizando os mesmos atributos da criação."""
    response.delete_cookie(
        key="access_token",
        path="/",
        samesite="lax",
        secure=settings.COOKIE_SECURE,
    )
