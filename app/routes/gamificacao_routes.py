from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_active_user
from app.database import get_db
from app.models.usuario_model import Usuario
from app.schemas.gamificacao_schema import CheckinResponse, GamificacaoResumoResponse
from app.services.gamificacao_service import GamificacaoService

router = APIRouter(
    prefix="/gamificacao",
    tags=["Gamificação"],
)


@router.get("/resumo", response_model=GamificacaoResumoResponse)
def obter_resumo_gamificacao(
    db: Session = Depends(get_db),
    usuario_logado: Usuario = Depends(get_current_active_user),
):
    """Retorna XP, nível, patente, sequência e missões do Radar Vivo do usuário logado."""
    return GamificacaoService.obter_resumo(db, usuario_logado)


@router.post("/checkin", response_model=CheckinResponse)
def registrar_checkin_diario(
    db: Session = Depends(get_db),
    usuario_logado: Usuario = Depends(get_current_active_user),
):
    """Confirma a revisão financeira do dia (idempotente) e concede XP de vigilância."""
    return GamificacaoService.realizar_checkin(db, usuario_logado)
