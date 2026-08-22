from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

from app.config import settings

# Corrige o prefixo caso a URL venha como postgres:// (padrão de alguns provedores na nuvem)
db_url = settings.DATABASE_URL
if db_url and db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql://", 1)

# Cria a conexão principal com proteções contra timeout e conexões mortas
engine = create_engine(
    db_url,
    pool_pre_ping=True,  # Testa a conexão antes de cada consulta; reconecta automaticamente se caiu
    pool_recycle=300,    # Descarta e recria conexões com mais de 5 minutos de inatividade
    pool_size=5,         # Limite ideal de conexões para evitar estourar limites de planos gratuitos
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