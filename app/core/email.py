import logging
import smtplib
from email.message import EmailMessage

from fastapi import HTTPException, status

from app.config import settings

logger = logging.getLogger(__name__)


class EmailService:
    """
    Serviço responsável pelo envio de e-mails.

    Neste projeto usamos Brevo SMTP para enviar:
    - PIN de recuperação de senha
    """

    @staticmethod
    def enviar_email(destinatario: str, assunto: str, conteudo: str):
        """
        Envia um e-mail simples em formato texto.

        Parâmetros:
        - destinatario: e-mail que receberá a mensagem
        - assunto: título do e-mail
        - conteudo: corpo da mensagem
        """
        if (
            not settings.BREVO_SMTP_SERVER
            or not settings.BREVO_SMTP_LOGIN
            or not settings.BREVO_SMTP_KEY
            or not settings.MAIL_FROM
        ):
            logger.error("Configuração SMTP incompleta para envio de e-mail.")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Serviço de e-mail não configurado no servidor.",
            )

        mensagem = EmailMessage()
        mensagem["Subject"] = assunto
        mensagem["From"] = f"{settings.MAIL_FROM_NAME} <{settings.MAIL_FROM}>"
        mensagem["To"] = destinatario
        mensagem.set_content(conteudo)

        try:
            with smtplib.SMTP(
                settings.BREVO_SMTP_SERVER,
                settings.BREVO_SMTP_PORT,
                timeout=15,
            ) as servidor:
                # Inicia conexão segura TLS
                servidor.starttls()

                # Faz login no SMTP da Brevo
                servidor.login(
                    settings.BREVO_SMTP_LOGIN,
                    settings.BREVO_SMTP_KEY,
                )

                # Envia a mensagem
                servidor.send_message(mensagem)

        except smtplib.SMTPAuthenticationError as erro:
            logger.error(
                "Falha de autenticação SMTP para %s (código %s). Verifique BREVO_SMTP_LOGIN e BREVO_SMTP_KEY.",
                destinatario,
                erro.smtp_code,
            )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Não foi possível autenticar no servidor de e-mail. Verifique as credenciais SMTP configuradas.",
            ) from erro
        except (smtplib.SMTPException, OSError) as erro:
            logger.exception("Falha ao enviar e-mail via SMTP para %s", destinatario)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Serviço de e-mail indisponível no momento. Tente novamente em instantes.",
            ) from erro

    @staticmethod
    def enviar_pin_recuperacao(destinatario: str, pin: str):
        """
        Envia o PIN de recuperação de senha para o usuário.
        """
        assunto = "Código de recuperação de senha"

        conteudo = f"""
Olá!

Você solicitou a recuperação de senha no Projeto Financeiro.

Seu código PIN é:

{pin}

Este código expira em 10 minutos.

Se você não solicitou essa recuperação, ignore este e-mail.

Atenciosamente,
Projeto Financeiro
"""

        EmailService.enviar_email(destinatario, assunto, conteudo)
