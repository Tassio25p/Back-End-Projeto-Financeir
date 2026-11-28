from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address


def get_real_client_ip(request: Request) -> str:
    """Extrai o IP real do cliente a partir de X-Forwarded-For com fallback para get_remote_address."""
    # Atrás do proxy reverso do Render, get_remote_address retorna o IP do proxy; X-Forwarded-For preserva o cliente.
    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        first_ip = forwarded_for.split(",")[0].strip()
        if first_ip:
            return first_ip
    return get_remote_address(request)


limiter = Limiter(key_func=get_real_client_ip)
