from pydantic import BaseModel, Field
from datetime import date, datetime
from decimal import Decimal
from typing import Optional


# Campos comuns da transação
class TransacaoBase(BaseModel):
    descricao: str
    valor: Decimal
    tipo: str  # receita ou despesa
    data: date
    metodo_pagamento: Optional[str] = None
    observacao: Optional[str] = None
    categoria_id: int
    is_recorrente: Optional[bool] = False
    is_fixed: Optional[bool] = False
    is_parcelado: Optional[bool] = False
    num_parcelas: Optional[int] = None
    parcela_atual: Optional[int] = None
    grupo_parcela_id: Optional[str] = None
    status: Optional[str] = "pago"  # pago ou pendente
    data_vencimento: Optional[date] = None


# Schema para criar transação
class TransacaoCreate(TransacaoBase):
    meses_recorrencia: Optional[int] = Field(default=12, ge=2, le=24)


# Schema para atualizar transação
class TransacaoUpdate(BaseModel):
    descricao: Optional[str] = None
    valor: Optional[Decimal] = None
    tipo: Optional[str] = None
    data: Optional[date] = None
    metodo_pagamento: Optional[str] = None
    observacao: Optional[str] = None
    categoria_id: Optional[int] = None
    is_recorrente: Optional[bool] = None
    is_fixed: Optional[bool] = None
    is_parcelado: Optional[bool] = None
    num_parcelas: Optional[int] = None
    parcela_atual: Optional[int] = None
    grupo_parcela_id: Optional[str] = None
    status: Optional[str] = None
    data_vencimento: Optional[date] = None


# Schema para devolver transação ao frontend
class TransacaoResponse(TransacaoBase):
    id: int
    usuario_id: int
    criado_em: datetime

    class Config:
        from_attributes = True