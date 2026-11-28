from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

from app.config import settings

# Corrige o prefixo caso a URL venha como postgres:// (padrão de alguns provedores na nuvem)
db_url = settings.DATABASE_URL
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql://", 1)

# Evita que workers travem indefinidamente durante a hibernação do NeonDB e exige TLS fora do localhost.
connect_args = {"connect_timeout": 10}
if "sslmode=" not in db_url and not any(host in db_url for host in ("localhost", "127.0.0.1")):
    connect_args["sslmode"] = "require"

# pool_pre_ping e pool_recycle recuperam conexões encerradas após scale-to-zero do NeonDB.
engine = create_engine(
    db_url,
    connect_args=connect_args,
    pool_pre_ping=True,
    pool_recycle=300,
    pool_size=5,
    max_overflow=10
)

# Cria sessões de banco
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

# Base que será usada pelos models
Base = declarative_base()

# Função injetora de dependência nas rotas
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()