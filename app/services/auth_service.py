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
    def registrar(db: Session, dados: UsuarioCreate):
        """
        Registra um novo usuário no sistema e cria categorias iniciais.
        """

        email_clean = dados.email.strip().lower()
        usuario_existente = UsuarioRepository.buscar_por_email(db, email_clean)

        if usuario_existente:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="E-mail já cadastrado."
            )

        senha_hash = gerar_hash_senha(dados.senha)

        novo_usuario = Usuario(
            nome=dados.nome,
            email=email_clean,
            telefone=dados.telefone,
            senha_hash=senha_hash,
            provedor_auth="local",
            email_verificado=False,
            ativo=True,
            configuracao_inicial_concluida=False
        )

        usuario_criado = UsuarioRepository.criar(db, novo_usuario)

        # Seed de categorias padrão de boas-vindas
        try:
            for cat in CATEGORIAS_PADRAO:
                nova_categoria = Categoria(
                    nome=cat["nome"],
                    tipo=cat["tipo"],
                    cor=cat["cor"],
                    icone=cat["icone"],
                    usuario_id=usuario_criado.id
                )
                db.add(nova_categoria)
            db.commit()
        except Exception:
            db.rollback()

        return usuario_criado

    @staticmethod
    def login(db: Session, dados: LoginRequest):
        """
        Realiza login com e-mail e senha.
        """

        email_clean = dados.email.strip().lower()
        usuario = UsuarioRepository.buscar_por_email(db, email_clean)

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

        token = criar_token_acesso({
            "sub": str(usuario.id),
            "email": usuario.email
        })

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
        id_info = None

        # 1. Tenta obter o perfil através do endpoint UserInfo usando o access_token
        try:
            resp = http_requests.get(
                "https://www.googleapis.com/oauth2/v3/userinfo",
                headers={"Authorization": f"Bearer {credential}"},
                timeout=5
            )
            if resp.status_code == 200:
                id_info = resp.json()
        except Exception:
            id_info = None

        # 2. Fallback: se falhar o UserInfo API, tenta validar como ID Token JWT do Google
        if not id_info or not id_info.get("email"):
            try:
                id_info = id_token.verify_oauth2_token(
                    credential,
                    google_requests.Request(),
                    settings.GOOGLE_CLIENT_ID
                )
            except Exception:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Token do Google inválido ou expirado."
                )

        email_raw = id_info.get("email")
        if not email_raw:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="E-mail não fornecido pelo Google."
            )

        email_clean = email_raw.strip().lower()
        name = id_info.get("name") or email_clean.split("@")[0]
        picture = id_info.get("picture")
        google_sub_id = id_info.get("sub")

        # Busca estrita no banco pelo email sanitizado
        usuario = UsuarioRepository.buscar_por_email(db, email_clean)

        if not usuario:
            novo_usuario = Usuario(
                nome=name,
                email=email_clean,
                foto_url=picture,
                senha_hash=None,
                provedor_auth="google",
                google_id=google_sub_id,
                email_verificado=True,
                ativo=True,
                saldo_inicial=0,
                configuracao_inicial_concluida=False
            )
            usuario = UsuarioRepository.criar(db, novo_usuario)

            # Seed de categorias padrão para novos usuários do Google
            try:
                for cat in CATEGORIAS_PADRAO:
                    nova_categoria = Categoria(
                        nome=cat["nome"],
                        tipo=cat["tipo"],
                        cor=cat["cor"],
                        icone=cat["icone"],
                        usuario_id=usuario.id
                    )
                    db.add(nova_categoria)
                db.commit()
            except Exception:
                db.rollback()
        else:
            if not usuario.google_id:
                usuario.google_id = google_sub_id
                if picture and not usuario.foto_url:
                    usuario.foto_url = picture
                db.commit()
                db.refresh(usuario)

        if not usuario.ativo:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Usuário inativo."
            )

        # O 'sub' do JWT DEVE ser estritamente o ID numérico real do usuário no nosso banco de dados
        token = criar_token_acesso({
            "sub": str(usuario.id),
            "email": usuario.email
        })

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


