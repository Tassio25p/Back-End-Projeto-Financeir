from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

from app.config import settings
from app.routes.auth_routes import router as auth_router
from app.routes.usuario_routes import router as usuario_router
from app.routes.categoria_routes import router as categoria_router
from app.routes.transacao_routes import router as transacao_router
from app.routes.dashboard_routes import router as dashboard_router
from app.routes.meta_routes import router as meta_router
from app.routes.orcamento_routes import router as orcamento_router


limiter = Limiter(key_func=get_remote_address)

app = FastAPI(
    title="Projeto Financeiro API",
    description="API para controle financeiro pessoal com autenticação, transações, categorias, metas e orçamentos.",
    version="1.0.0"
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)



# Lista de origens permitidas explícitas para cookies HttpOnly cross-site.
origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "https://financeirovest.vercel.app",
    "https://projeto-financeiro-frontend-nine.vercel.app",
]

if settings.FRONTEND_URL:
    url = settings.FRONTEND_URL.rstrip("/")
    if url not in origins:
        origins.append(url)

if settings.FRONTEND_PROD_URL:
    url = settings.FRONTEND_PROD_URL.rstrip("/")
    if url not in origins:
        origins.append(url)


# Middleware de CORS.
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)




# Rotas da aplicação
app.include_router(auth_router)
app.include_router(usuario_router)
app.include_router(categoria_router)
app.include_router(transacao_router)
app.include_router(dashboard_router)
app.include_router(meta_router)
app.include_router(orcamento_router)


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