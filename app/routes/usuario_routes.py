from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.cookies import remover_cookie_sessao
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
    response: Response,
    db: Session = Depends(get_db),
    usuario_logado: Usuario = Depends(get_current_active_user)
):
    """
    Desativa a conta do usuário autenticado, persiste no banco e limpa o cookie de sessão.
    """
    usuario_logado.ativo = False
    db.commit()
    db.refresh(usuario_logado)
    remover_cookie_sessao(response)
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


@router.put("/configuracao-inicial", response_model=UsuarioResponse)
@router.post("/configuracao-inicial", response_model=UsuarioResponse)
def salvar_configuracao_inicial(
    dados: UsuarioUpdate,
    db: Session = Depends(get_db),
    usuario_atual: Usuario = Depends(get_current_active_user)
):
    """
    Salva a configuração inicial do usuário (saldo inicial e renda mensal)
    e marca a configuração inicial como concluída.
    """
    dados_atualizados = dados.model_dump(exclude_unset=True)

    if "renda_mensal_planejada" in dados_atualizados:
        if "renda_mensal" not in dados_atualizados or dados_atualizados["renda_mensal"] is None:
            dados_atualizados["renda_mensal"] = dados_atualizados.pop("renda_mensal_planejada")
        else:
            dados_atualizados.pop("renda_mensal_planejada")

    dados_atualizados["configuracao_inicial_concluida"] = True

    return UsuarioRepository.atualizar(
        db,
        usuario_atual,
        dados_atualizados
    )
