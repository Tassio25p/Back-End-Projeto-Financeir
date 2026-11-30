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

    def __init__(self):
        # Banco de dados
        self.DATABASE_URL = os.getenv("DATABASE_URL")
        if not self.DATABASE_URL or not self.DATABASE_URL.strip():
            raise RuntimeError(
                "A variável de ambiente DATABASE_URL é obrigatória e não foi definida."
            )

        # Ambiente e Cookies
        self.ENVIRONMENT = os.getenv("ENVIRONMENT", "production").strip().lower()
        self.IS_DEVELOPMENT = self.ENVIRONMENT in ("development", "dev", "local")
        self.IS_PRODUCTION = not self.IS_DEVELOPMENT
        cookie_secure_env = os.getenv("COOKIE_SECURE")
        if cookie_secure_env is not None:
            self.COOKIE_SECURE = cookie_secure_env.strip().lower() in ("1", "true", "yes", "on")
        else:
            self.COOKIE_SECURE = self.IS_PRODUCTION

        # Segurança / JWT
        self.SECRET_KEY = os.getenv("SECRET_KEY")
        if not self.SECRET_KEY or not self.SECRET_KEY.strip():
            raise RuntimeError(
                "A variável de ambiente SECRET_KEY é obrigatória e não foi definida."
            )

        self.ALGORITHM = os.getenv("ALGORITHM", "HS256")
        self.ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", 10080))
        self.COOKIE_MAX_AGE = self.ACCESS_TOKEN_EXPIRE_MINUTES * 60

        # Frontend / CORS
        raw_allowed_origins = os.getenv("ALLOWED_ORIGINS", "")
        self.ALLOWED_ORIGINS = [
            origin.strip().rstrip("/")
            for origin in raw_allowed_origins.split(",")
            if origin.strip()
        ] or [
            "http://localhost:5173",
            "https://financeirovest.vercel.app",
        ]

        # Brevo SMTP (aceita aliases comuns para evitar falha silenciosa por nome de variável)
        self.BREVO_SMTP_SERVER = (os.getenv("BREVO_SMTP_SERVER") or "").strip()
        self.BREVO_SMTP_PORT = int(os.getenv("BREVO_SMTP_PORT", 587))
        self.BREVO_SMTP_LOGIN = (
            os.getenv("BREVO_SMTP_LOGIN") or os.getenv("BREVO_SMTP_USER") or ""
        ).strip()
        self.BREVO_SMTP_KEY = (
            os.getenv("BREVO_SMTP_KEY") or os.getenv("BREVO_SMTP_PASSWORD") or ""
        ).strip()

        # Remetente dos e-mails
        self.MAIL_FROM = (
            os.getenv("MAIL_FROM") or os.getenv("EMAIL_FROM") or self.BREVO_SMTP_LOGIN or ""
        ).strip()
        self.MAIL_FROM_NAME = (os.getenv("MAIL_FROM_NAME") or "Projeto Financeiro").strip()

        # Google OAuth 2.0 Client ID
        self.GOOGLE_CLIENT_ID = os.getenv(
            "GOOGLE_CLIENT_ID",
            "122505319139-lvkr0ht69ub8il4fefuc9mou7nahe5tm.apps.googleusercontent.com",
        )


settings = Settings()
