from datetime import date
from decimal import Decimal
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class ItemImportacaoPreview(BaseModel):
    """Representa um lançamento extraído do extrato bancário para revisão do usuário."""

    descricao: str
    valor: Decimal = Field(gt=0)
    tipo: Literal["receita", "despesa"]
    data: date
    metodo_pagamento: str = "Outro"
    categoria_id: Optional[int] = None
    possivel_duplicata: bool = False


class RespostaImportacaoPreview(BaseModel):
    """Resposta da etapa de pré-visualização da importação."""

    itens: List[ItemImportacaoPreview]
    total_lidos: int
    total_duplicatas: int
    erros: List[str]


class ItemImportacaoConfirmar(BaseModel):
    """Item validado enviado pelo usuário para gravação em lote."""

    descricao: str = Field(min_length=1, max_length=150)
    valor: Decimal = Field(gt=0)
    tipo: Literal["receita", "despesa"]
    data: date
    metodo_pagamento: str = Field(default="Outro", max_length=50)
    observacao: Optional[str] = Field(default=None, max_length=255)
    categoria_id: int


class ConfirmarImportacaoRequest(BaseModel):
    """Payload da confirmação em lote com limite máximo de 500 lançamentos."""

    itens: List[ItemImportacaoConfirmar] = Field(min_length=1, max_length=500)


class RespostaImportacaoConfirmar(BaseModel):
    """Resposta da gravação em lote."""

    importadas: int
