from dotenv import load_dotenv
import os

# Carrega as variáveis do arquivo .env
load_dotenv()


class Settings:
    """
    Classe central de configurações do projeto.

    Todas as variáveis sensíveis ficam no .env
    e são lidas por esta classe.
    """

    # Banco de dados
    DATABASE_URL = os.getenv("DATABASE_URL")
    if not DATABASE_URL or not DATABASE_URL.strip():
        raise RuntimeError(
            "A variável de ambiente DATABASE_URL é obrigatória e não foi definida."
        )

    # Ambiente e Cookies
    ENVIRONMENT = os.getenv("ENVIRONMENT", "production").strip().lower()
    IS_DEVELOPMENT = ENVIRONMENT in ("development", "dev", "local")
    IS_PRODUCTION = not IS_DEVELOPMENT
    _cookie_secure_env = os.getenv("COOKIE_SECURE")
    if _cookie_secure_env is not None:
        COOKIE_SECURE = _cookie_secure_env.strip().lower() in ("1", "true", "yes", "on")
    else:
        COOKIE_SECURE = IS_PRODUCTION

    # Segurança / JWT
    SECRET_KEY = os.getenv("SECRET_KEY")
    if not SECRET_KEY or not SECRET_KEY.strip():
        raise RuntimeError(
            "A variável de ambiente SECRET_KEY é obrigatória e não foi definida."
        )

    ALGORITHM = os.getenv("ALGORITHM", "HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", 10080))
    COOKIE_MAX_AGE = ACCESS_TOKEN_EXPIRE_MINUTES * 60

    # Frontend / CORS
    _raw_allowed_origins = os.getenv("ALLOWED_ORIGINS", "")
    ALLOWED_ORIGINS = [
        origin.strip().rstrip("/")
        for origin in _raw_allowed_origins.split(",")
        if origin.strip()
    ] or [
        "http://localhost:5173",
        "https://financeirovest.vercel.app",
    ]

    # Brevo SMTP
    BREVO_SMTP_SERVER = os.getenv("BREVO_SMTP_SERVER")
    BREVO_SMTP_PORT = int(os.getenv("BREVO_SMTP_PORT", 587))
    BREVO_SMTP_LOGIN = os.getenv("BREVO_SMTP_LOGIN")
    BREVO_SMTP_KEY = os.getenv("BREVO_SMTP_KEY")

    # Remetente dos e-mails
    MAIL_FROM = os.getenv("MAIL_FROM")
    MAIL_FROM_NAME = os.getenv("MAIL_FROM_NAME", "Projeto Financeiro")

    # Google OAuth 2.0 Client ID
    GOOGLE_CLIENT_ID = os.getenv(
        "GOOGLE_CLIENT_ID",
        "122505319139-lvkr0ht69ub8il4fefuc9mou7nahe5tm.apps.googleusercontent.com"
    )


settings = Settings()
