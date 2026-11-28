import logging
import requests as http_requests
from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from google.oauth2 import id_token
from google.auth.transport import requests as google_requests

from app.config import settings
from app.models.usuario_model import Usuario
from app.models.categoria_model import Categoria
from app.repositories.usuario_repository import UsuarioRepository
from app.schemas.usuario_schema import UsuarioCreate
from app.schemas.auth_schema import LoginRequest
from app.core.security import gerar_hash_senha, verificar_senha, criar_token_acesso

logger = logging.getLogger(__name__)


CATEGORIAS_PADRAO = [
    {"nome": "Alimentação", "tipo": "despesa", "cor": "#EF4444", "icone": "Utensils"},
    {"nome": "Moradia", "tipo": "despesa", "cor": "#3B82F6", "icone": "Home"},
    {"nome": "Transporte", "tipo": "despesa", "cor": "#F59E0B", "icone": "Car"},
    {"nome": "Lazer", "tipo": "despesa", "cor": "#10B981", "icone": "Gamepad2"},
    {"nome": "Saúde", "tipo": "despesa", "cor": "#8B5CF6", "icone": "HeartPulse"},
    {"nome": "Salário", "tipo": "receita", "cor": "#06B6D4", "icone": "Wallet"},
    {"nome": "Renda Extra", "tipo": "receita", "cor": "#10B981", "icone": "Briefcase"},
    {"nome": "Presente / Bonificação", "tipo": "receita", "cor": "#EC4899", "icone": "ShoppingBag"},
    {"nome": "Freelance / Bico", "tipo": "receita", "cor": "#6366F1", "icone": "Briefcase"},
    {"nome": "Ajuste de Saldo", "tipo": "receita", "cor": "#6B7280", "icone": "Tag"},
    {"nome": "Outros", "tipo": "despesa", "cor": "#6B7280", "icone": "Tag"}
]


class AuthService:
    """
    Camada de serviço da autenticação.

    Contém regras:
    - verificar se e-mail já existe
    - gerar hash da senha
    - criar usuário e categorias padrão de boas-vindas
    - validar login tradicional e com Google
    - criar token JWT
    """

    @staticmethod
    def _criar_categorias_padrao(db: Session, usuario_id: int) -> None:
        """Cria as categorias iniciais de boas-vindas sem bloquear o cadastro em caso de falha."""
        try:
            for item in CATEGORIAS_PADRAO:
                db.add(
                    Categoria(
                        nome=item["nome"],
                        tipo=item["tipo"],
                        cor=item["cor"],
                        icone=item["icone"],
                        usuario_id=usuario_id,
                    )
                )
            db.commit()
        except Exception:
            db.rollback()
            logger.exception(
                "Erro ao criar categorias padrão para o usuário %s",
                usuario_id,
            )

    @staticmethod
    def _gerar_token_usuario(usuario: Usuario) -> str:
        """Gera o JWT usando estritamente o ID numérico local do usuário como sub."""
        return criar_token_acesso({
            "sub": str(usuario.id),
            "email": usuario.email,
        })

    @staticmethod
    def registrar(db: Session, dados: UsuarioCreate):
        """
        Registra um novo usuário no sistema e cria categorias iniciais.
        """

        email_limpo = dados.email.strip().lower()
        usuario_existente = UsuarioRepository.buscar_por_email(db, email_limpo)

        if usuario_existente:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="E-mail já cadastrado."
            )

        senha_hash = gerar_hash_senha(dados.senha)

        novo_usuario = Usuario(
            nome=dados.nome,
            email=email_limpo,
            telefone=dados.telefone,
            senha_hash=senha_hash,
            provedor_auth="local",
            email_verificado=False,
            ativo=True,
            configuracao_inicial_concluida=False
        )

        usuario_criado = UsuarioRepository.criar(db, novo_usuario)
        AuthService._criar_categorias_padrao(db, usuario_criado.id)

        return usuario_criado

    @staticmethod
    def login(db: Session, dados: LoginRequest):
        """
        Realiza login com e-mail e senha.
        """

        email_limpo = dados.email.strip().lower()
        usuario = UsuarioRepository.buscar_por_email(db, email_limpo)

        if not usuario:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="E-mail ou senha inválidos."
            )

        if not usuario.senha_hash:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Esta conta foi criada com o Google. Por favor, entre pelo botão do Google ou defina uma senha nas configurações do seu perfil."
            )

        senha_correta = verificar_senha(dados.senha, usuario.senha_hash)

        if not senha_correta:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="E-mail ou senha inválidos."
            )

        if not usuario.ativo:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Usuário inativo."
            )

        token = AuthService._gerar_token_usuario(usuario)

        return {
            "access_token": token,
            "token_type": "bearer"
        }

    @staticmethod
    def login_com_google(db: Session, credential: str):
        """
        Valida a credencial recebida do Google (access_token ou id_token)
        e efetua a autenticação ou registro do usuário.
        """
        dados_google = None

        # Tenta primeiro o endpoint UserInfo (fluxo com access_token); se falhar, valida como ID Token JWT.
        try:
            resposta_userinfo = http_requests.get(
                "https://www.googleapis.com/oauth2/v3/userinfo",
                headers={"Authorization": f"Bearer {credential}"},
                timeout=5
            )
            if resposta_userinfo.status_code == 200:
                dados_google = resposta_userinfo.json()
        except Exception:
            dados_google = None

        if not dados_google or not dados_google.get("email"):
            try:
                dados_google = id_token.verify_oauth2_token(
                    credential,
                    google_requests.Request(),
                    settings.GOOGLE_CLIENT_ID
                )
            except Exception as erro:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Token do Google inválido ou expirado."
                ) from erro

        email_bruto = dados_google.get("email")
        if not email_bruto:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="E-mail não fornecido pelo Google."
            )

        email_limpo = email_bruto.strip().lower()
        nome = dados_google.get("name") or email_limpo.split("@")[0]
        foto_url = dados_google.get("picture")
        google_sub_id = dados_google.get("sub")

        usuario = UsuarioRepository.buscar_por_email(db, email_limpo)

        if not usuario:
            novo_usuario = Usuario(
                nome=nome,
                email=email_limpo,
                foto_url=foto_url,
                senha_hash=None,
                provedor_auth="google",
                google_id=google_sub_id,
                email_verificado=True,
                ativo=True,
                saldo_inicial=0,
                configuracao_inicial_concluida=False
            )
            usuario = UsuarioRepository.criar(db, novo_usuario)
            AuthService._criar_categorias_padrao(db, usuario.id)
        else:
            if not usuario.google_id:
                usuario.google_id = google_sub_id
                if foto_url and not usuario.foto_url:
                    usuario.foto_url = foto_url
                db.commit()
                db.refresh(usuario)

        if not usuario.ativo:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Usuário inativo."
            )

        token = AuthService._gerar_token_usuario(usuario)

        return {
            "access_token": token,
            "token_type": "bearer",
            "usuario": {
                "id": usuario.id,
                "nome": usuario.nome,
                "email": usuario.email,
                "saldo_inicial": float(usuario.saldo_inicial or 0)
            }
        }

    @staticmethod
    def alterar_ou_definir_senha(db: Session, usuario: Usuario, senha_atual: str | None, nova_senha: str):
        """
        Define ou altera a senha do usuário.
        - Se o usuário não possui senha (conta Google), permite criar sem senha_atual.
        - Se o usuário já possui senha, valida a senha_atual antes de alterar.
        """
        tinha_senha = bool(usuario.senha_hash)

        if tinha_senha:
            if not senha_atual:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="A senha atual é obrigatória."
                )
            if not verificar_senha(senha_atual, usuario.senha_hash):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Senha atual incorreta."
                )

        usuario.senha_hash = gerar_hash_senha(nova_senha)
        db.commit()
        db.refresh(usuario)

        return {
            "mensagem": "Senha criada com sucesso!" if not tinha_senha else "Senha alterada com sucesso!",
            "tem_senha": True
        }


