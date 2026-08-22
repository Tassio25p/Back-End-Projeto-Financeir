from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_active_user
from app.models.usuario_model import Usuario
from app.schemas.usuario_schema import UsuarioResponse, UsuarioUpdate, DefinirSenhaRequest
from app.repositories.usuario_repository import UsuarioRepository
from app.services.auth_service import AuthService
from app.database import get_db

# O nome precisa ser router, porque no main.py importamos router
router = APIRouter(
    prefix="/usuarios",
    tags=["Usuários"]
)


@router.get("/me", response_model=UsuarioResponse)
def buscar_meu_perfil(
    usuario_logado: Usuario = Depends(get_current_active_user)
):
    """
    Retorna os dados do usuário autenticado.

    Essa rota exige:
    - token JWT válido
    - usuário ativo
    """
    return usuario_logado


@router.delete("/me", response_model=UsuarioResponse)  
def desativar_conta(
    usuario_logado: Usuario = Depends(get_current_active_user)
):
    """
    Desativa a conta do usuário autenticado.
    """
    usuario_logado.ativo = False
    return usuario_logado


@router.put("/me", response_model=UsuarioResponse)
def atualizar_meu_perfil(
    dados: UsuarioUpdate,
    db: Session = Depends(get_db),
    usuario_logado: Usuario = Depends(get_current_active_user)
):
    """
    Atualiza os dados do usuário autenticado.
    """
    dados_atualizados = dados.model_dump(exclude_unset=True)

    return UsuarioRepository.atualizar(
        db,
        usuario_logado,
        dados_atualizados
    )


@router.put("/senha")
def definir_ou_alterar_senha(
    dados: DefinirSenhaRequest,
    db: Session = Depends(get_db),
    usuario_logado: Usuario = Depends(get_current_active_user)
):
    """
    Define ou altera a senha do usuário logado.
    Contas sem senha (Google) não necessitam informar a senha_atual.
    """
    return AuthService.alterar_ou_definir_senha(
        db,
        usuario_logado,
        dados.senha_atual,
        dados.nova_senha
    )