from datetime import datetime
from typing import List
from pydantic import BaseModel, ConfigDict


class MissaoHojeResponse(BaseModel):
    codigo: str
    titulo: str
    descricao: str
    xp_recompensa: int
    concluida: bool
    rota_destino: str


class EventoGamificacaoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tipo_evento: str
    xp_ganho: int
    descricao: str
    criado_em: datetime


class GamificacaoResumoResponse(BaseModel):
    xp_total: int
    nivel: int
    titulo_nivel: str
    xp_inicio_nivel: int
    xp_proximo_nivel: int
    xp_no_nivel_atual: int
    xp_necessario_nivel: int
    progresso_percentual: int
    sequencia_atual: int
    melhor_sequencia: int
    checkin_hoje_feito: bool
    missoes_hoje: List[MissaoHojeResponse]
    ultimos_eventos: List[EventoGamificacaoResponse]


class CheckinResponse(BaseModel):
    ja_realizado_hoje: bool
    xp_ganho: int
    subiu_nivel: bool
    resumo: GamificacaoResumoResponse
