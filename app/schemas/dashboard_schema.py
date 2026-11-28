from datetime import date
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel


class DashboardTransacaoResponse(BaseModel):
    """
    Representa uma transação exibida no dashboard.
    """
    id: int
    descricao: str
    valor: Decimal
    tipo: str
    data: date
    metodo_pagamento: Optional[str] = None
    observacao: Optional[str] = None
    categoria_id: int
    categoria_nome: Optional[str] = None
    categoria_cor: Optional[str] = None
    categoria_icone: Optional[str] = None
    status: str = "pago"
    data_vencimento: Optional[date] = None
    is_fixed: bool = False

    class Config:
        from_attributes = True


class ProximoVencimentoResponse(BaseModel):
    """
    Representa uma conta pendente a vencer exibida no radar.
    """
    id: int
    descricao: str
    valor: Decimal
    tipo: str
    data: date
    data_vencimento: Optional[date] = None
    categoria_id: int
    categoria_nome: Optional[str] = None
    categoria_cor: Optional[str] = None
    categoria_icone: Optional[str] = None
    status: str = "pendente"
    is_fixed: bool = False


class DashboardCategoriaResumo(BaseModel):
    """
    Representa o total gasto por categoria.
    """

    categoria: str
    cor: Optional[str] = None
    icone: Optional[str] = None
    total: Decimal


class DashboardOrcamentoResumo(BaseModel):
    """
    Representa o acompanhamento de um orçamento.
    """

    orcamento_id: int
    categoria_id: int
    categoria: str
    cor: Optional[str] = None
    icone: Optional[str] = None
    mes: int
    ano: int
    valor_limite: Decimal
    gasto_atual: Decimal
    valor_restante: Decimal
    percentual_utilizado: Decimal
    status: str


class DashboardResumoResponse(BaseModel):
    """
    Resposta principal do dashboard.
    """

    saldo: Decimal
    saldo_atual: Decimal = Decimal("0.00")
    total_receitas: Decimal
    total_despesas: Decimal
    total_pendente_mes: Decimal = Decimal("0.00")
    saldo_livre: Decimal = Decimal("0.00")
    dias_restantes_mes: int = 1
    saldo_livre_diario: Decimal = Decimal("0.00")
    var_receitas_porcentagem: Decimal = Decimal("0.00")
    var_despesas_porcentagem: Decimal = Decimal("0.00")
    quantidade_transacoes: int
    ultimas_transacoes: List[DashboardTransacaoResponse]
    proximos_vencimentos: List[ProximoVencimentoResponse] = []
    gastos_por_categoria: List[DashboardCategoriaResumo]
    orcamentos: List[DashboardOrcamentoResumo]


class ProjecaoMesResponse(BaseModel):
    """Representa um mês projetado no fluxo de caixa futuro."""

    mes: int
    ano: int
    rotulo: str
    receitas_previstas: Decimal
    despesas_previstas: Decimal
    despesas_recorrentes: Decimal
    despesas_parceladas: Decimal
    saldo_mes: Decimal
    saldo_acumulado_projetado: Decimal


class ProjecaoFluxoResponse(BaseModel):
    """Resposta da projeção de fluxo de caixa para os próximos meses."""

    saldo_atual: Decimal
    meses: List[ProjecaoMesResponse]
    meses_negativos: int
    comprometimento_medio_mensal: float
