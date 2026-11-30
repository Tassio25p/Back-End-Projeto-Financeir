import os
import smtplib
import unittest
from unittest.mock import MagicMock, patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import CodigoRecuperacaoSenha, Usuario
from app.schemas.auth_schema import ForgotPasswordRequest


class TestEmailERecuperacaoSenha(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(bind=self.engine)
        SessionLocal = sessionmaker(bind=self.engine)
        self.db = SessionLocal()

        self.usuario = Usuario(
            nome="Teste Email",
            email="usuario@teste.com",
            senha_hash="hash_fake",
            ativo=True,
        )
        self.db.add(self.usuario)
        self.db.commit()
        self.db.refresh(self.usuario)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_enviar_email_smtp_auth_error_retorna_503_controlado(self):
        from app.core.email import EmailService

        servidor_mock = MagicMock()
        servidor_mock.login.side_effect = smtplib.SMTPAuthenticationError(
            535, b"5.7.8 Authentication failed"
        )
        cm = MagicMock()
        cm.__enter__.return_value = servidor_mock

        with (
            patch("app.core.email.settings.BREVO_SMTP_SERVER", "smtp-relay.brevo.com"),
            patch("app.core.email.settings.BREVO_SMTP_PORT", 587),
            patch("app.core.email.settings.BREVO_SMTP_LOGIN", "login@smtp-brevo.com"),
            patch("app.core.email.settings.BREVO_SMTP_KEY", "xsmtpsib-chave-invalida"),
            patch("app.core.email.settings.MAIL_FROM", "remetente@teste.com"),
            patch("app.core.email.smtplib.SMTP", return_value=cm),
        ):
            with self.assertRaises(HTTPException) as ctx:
                EmailService.enviar_email("usuario@teste.com", "Assunto", "Corpo")

        self.assertEqual(ctx.exception.status_code, 503)

    def test_enviar_email_sem_config_smtp_retorna_503(self):
        from app.core.email import EmailService

        with (
            patch("app.core.email.settings.BREVO_SMTP_SERVER", None),
            patch("app.core.email.settings.BREVO_SMTP_LOGIN", None),
            patch("app.core.email.settings.BREVO_SMTP_KEY", None),
        ):
            with self.assertRaises(HTTPException) as ctx:
                EmailService.enviar_email("usuario@teste.com", "Assunto", "Corpo")

        self.assertEqual(ctx.exception.status_code, 503)

    def test_solicitar_recuperacao_marca_codigo_usado_se_email_falhar(self):
        from app.services.password_recovery_service import PasswordRecoveryService

        with patch(
            "app.services.password_recovery_service.EmailService.enviar_pin_recuperacao",
            side_effect=HTTPException(status_code=503, detail="Falha SMTP"),
        ):
            with self.assertRaises(HTTPException) as ctx:
                PasswordRecoveryService.solicitar_recuperacao(
                    self.db,
                    ForgotPasswordRequest(email="usuario@teste.com"),
                )

        self.assertEqual(ctx.exception.status_code, 503)
        codigo_salvo = (
            self.db.query(CodigoRecuperacaoSenha)
            .filter(CodigoRecuperacaoSenha.email == "usuario@teste.com")
            .first()
        )
        self.assertIsNotNone(codigo_salvo)
        self.assertTrue(codigo_salvo.usado)

    def test_config_mail_from_aceita_fallback_email_from(self):
        from app.config import Settings

        env_simulado = {
            "DATABASE_URL": os.getenv("DATABASE_URL", "sqlite:///:memory:"),
            "SECRET_KEY": os.getenv("SECRET_KEY", "segredo-teste"),
            "EMAIL_FROM": "noreply@financas.com",
            "BREVO_SMTP_USER": "user@smtp-brevo.com",
            "BREVO_SMTP_PASSWORD": "xsmtpsib-password",
        }
        with patch.dict(os.environ, env_simulado, clear=True):
            cfg = Settings()

        self.assertEqual(cfg.MAIL_FROM, "noreply@financas.com")
        self.assertEqual(cfg.BREVO_SMTP_LOGIN, "user@smtp-brevo.com")
        self.assertEqual(cfg.BREVO_SMTP_KEY, "xsmtpsib-password")


if __name__ == "__main__":
    unittest.main()
