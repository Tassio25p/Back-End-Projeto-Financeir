import logging
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.config import settings
from app.core.limiter import limiter
from app.routes.auth_routes import router as auth_router
from app.routes.usuario_routes import router as usuario_router
from app.routes.categoria_routes import router as categoria_router
from app.routes.transacao_routes import router as transacao_router
from app.routes.dashboard_routes import router as dashboard_router
from app.routes.meta_routes import router as meta_router
from app.routes.orcamento_routes import router as orcamento_router
from app.routes.gamificacao_routes import router as gamificacao_router

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Projeto Financeiro API",
    description="API para controle financeiro pessoal com autenticação, transações, categorias, metas e orçamentos.",
    version="1.0.0",
    docs_url="/docs" if settings.IS_DEVELOPMENT else None,
    redoc_url="/redoc" if settings.IS_DEVELOPMENT else None,
    openapi_url="/openapi.json" if settings.IS_DEVELOPMENT else None,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Captura exceções não tratadas, registra log interno e evita vazar stack trace."""
    logger.error(
        "Erro interno não tratado em %s %s",
        request.method,
        request.url.path,
        exc_info=True,
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Erro interno do servidor."},
    )


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    """Adiciona headers de segurança HTTP em todas as respostas."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if settings.IS_PRODUCTION:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response

# Middleware de CORS com origens, métodos e headers explícitos.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

# Rotas da aplicação
app.include_router(auth_router)
app.include_router(usuario_router)
app.include_router(categoria_router)
app.include_router(transacao_router)
app.include_router(dashboard_router)
app.include_router(meta_router)
app.include_router(orcamento_router)
app.include_router(gamificacao_router)


@app.get("/", tags=["Status"])
def home():
    """
    Rota inicial da API.

    Serve para verificar se o backend está funcionando.
    """
    return {
        "status": "online",
        "mensagem": "API do Projeto Financeiro funcionando!"
    }


@app.get("/health", tags=["Status"])
def health_check():
    """
    Rota leve de health check sem consulta ao banco de dados.
    """
    return {"status": "ok"}