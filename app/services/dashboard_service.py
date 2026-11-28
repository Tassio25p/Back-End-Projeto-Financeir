import calendar
from datetime import date
from decimal import Decimal
from sqlalchemy.orm import Session

from app.models.usuario_model import Usuario
from app.repositories.dashboard_repository import DashboardRepository


class DashboardService:
    """
    Service responsável pelos cálculos do Dashboard.

    Aqui ficam as regras e cálculos do resumo financeiro.
    As consultas ao banco ficam no DashboardRepository.
    """

    @staticmethod
    def _calcular_totais_e_variacoes(transacoes: list, hoje: date) -> dict:
        """Agrega totais gerais, pagos, pendentes no mês atual e variação percentual mensal."""
        total_receitas = Decimal("0.00")
        total_despesas = Decimal("0.00")
        receitas_pagas = Decimal("0.00")
        despesas_pagas = Decimal("0.00")
        total_pendente_mes = Decimal("0.00")

        ano_atual, mes_atual = hoje.year, hoje.month
        ano_anterior = ano_atual - 1 if mes_atual == 1 else ano_atual
        mes_anterior = 12 if mes_atual == 1 else mes_atual - 1

        receitas_mes_atual = Decimal("0.00")
        receitas_mes_anterior = Decimal("0.00")
        despesas_mes_atual = Decimal("0.00")
        despesas_mes_anterior = Decimal("0.00")

        for transacao in transacoes:
            status_transacao = getattr(transacao, "status", "pago") or "pago"
            esta_pago = status_transacao == "pago"
            mesmo_mes_atual = transacao.data.year == ano_atual and transacao.data.month == mes_atual
            mesmo_mes_anterior = transacao.data.year == ano_anterior and transacao.data.month == mes_anterior

            if transacao.tipo == "receita":
                total_receitas += transacao.valor
                if esta_pago:
                    receitas_pagas += transacao.valor
                if mesmo_mes_atual:
                    receitas_mes_atual += transacao.valor
                elif mesmo_mes_anterior:
                    receitas_mes_anterior += transacao.valor

            elif transacao.tipo == "despesa":
                total_despesas += transacao.valor
                if esta_pago:
                    despesas_pagas += transacao.valor
                if mesmo_mes_atual:
                    despesas_mes_atual += transacao.valor
                    if not esta_pago:
                        total_pendente_mes += transacao.valor
                elif mesmo_mes_anterior:
                    despesas_mes_anterior += transacao.valor

        var_receitas_porcentagem = (
            round(((receitas_mes_atual - receitas_mes_anterior) / receitas_mes_anterior) * 100, 2)
            if receitas_mes_anterior > 0 else Decimal("0.00")
        )
        var_despesas_porcentagem = (
            round(((despesas_mes_atual - despesas_mes_anterior) / despesas_mes_anterior) * 100, 2)
            if despesas_mes_anterior > 0 else Decimal("0.00")
        )

        return {
            "total_receitas": total_receitas,
            "total_despesas": total_despesas,
            "receitas_pagas": receitas_pagas,
            "despesas_pagas": despesas_pagas,
            "total_pendente_mes": total_pendente_mes,
            "var_receitas_porcentagem": Decimal(str(var_receitas_porcentagem)),
            "var_despesas_porcentagem": Decimal(str(var_despesas_porcentagem)),
        }

    @staticmethod
    def _agrupar_gastos_por_categoria(despesas_com_categoria: list) -> list:
        """Agrupa despesas por nome de categoria preservando metadados visuais."""
        categorias_resumo = {}
        for item in despesas_com_categoria:
            nome = item.categoria
            if nome not in categorias_resumo:
                categorias_resumo[nome] = {
                    "categoria": nome,
                    "cor": item.cor,
                    "icone": item.icone,
                    "total": Decimal("0.00"),
                }
            categorias_resumo[nome]["total"] += item.valor
        return list(categorias_resumo.values())

    @staticmethod
    def _calcular_resumo_orcamentos(orcamentos_do_usuario: list, transacoes: list) -> list:
        """Calcula gasto atual, restante, percentual utilizado e status de cada orçamento."""
        resumo_orcamentos = []
        for orcamento in orcamentos_do_usuario:
            gasto_atual = sum(
                (
                    transacao.valor
                    for transacao in transacoes
                    if (
                        transacao.tipo == "despesa"
                        and transacao.categoria_id == orcamento.categoria_id
                        and transacao.data.month == orcamento.mes
                        and transacao.data.year == orcamento.ano
                    )
                ),
                Decimal("0.00"),
            )

            valor_restante = orcamento.valor_limite - gasto_atual
            percentual_utilizado = (
                round((gasto_atual / orcamento.valor_limite) * 100, 2)
                if orcamento.valor_limite > 0 else Decimal("0.00")
            )
            status_orcamento = "ultrapassado" if gasto_atual > orcamento.valor_limite else "dentro_do_limite"

            resumo_orcamentos.append({
                "orcamento_id": orcamento.orcamento_id,
                "categoria_id": orcamento.categoria_id,
                "categoria": orcamento.categoria,
                "cor": orcamento.cor,
                "icone": orcamento.icone,
                "mes": orcamento.mes,
                "ano": orcamento.ano,
                "valor_limite": orcamento.valor_limite,
                "gasto_atual": gasto_atual,
                "valor_restante": valor_restante,
                "percentual_utilizado": percentual_utilizado,
                "status": status_orcamento,
            })
        return resumo_orcamentos

    @staticmethod
    def resumo(db: Session, usuario_logado: Usuario):
        """
        Retorna o resumo financeiro do usuário logado.
        """
        transacoes = DashboardRepository.listar_transacoes_do_usuario(db, usuario_logado.id)
        hoje = date.today()
        totais = DashboardService._calcular_totais_e_variacoes(transacoes, hoje)

        saldo_inicial = usuario_logado.saldo_inicial or Decimal("0.00")
        saldo = saldo_inicial + totais["total_receitas"] - totais["total_despesas"]
        saldo_atual = saldo_inicial + totais["receitas_pagas"] - totais["despesas_pagas"]
        saldo_livre = saldo_atual - totais["total_pendente_mes"]

        dias_no_mes = calendar.monthrange(hoje.year, hoje.month)[1]
        dias_restantes_mes = max(1, dias_no_mes - hoje.day + 1)
        saldo_livre_diario = round(saldo_livre / Decimal(str(dias_restantes_mes)), 2)

        ultimas_transacoes = DashboardRepository.listar_ultimas_transacoes_com_categoria(
            db, usuario_logado.id, limite=5
        )
        proximos_vencimentos = DashboardRepository.listar_proximos_vencimentos_com_categoria(
            db, usuario_logado.id, limite=5
        )
        despesas_com_categoria = DashboardRepository.listar_despesas_com_categoria(
            db, usuario_logado.id
        )
        orcamentos_do_usuario = DashboardRepository.listar_orcamentos_com_categoria(
            db, usuario_logado.id
        )

        return {
            "saldo": saldo,
            "saldo_atual": saldo_atual,
            "total_receitas": totais["total_receitas"],
            "total_despesas": totais["total_despesas"],
            "total_pendente_mes": totais["total_pendente_mes"],
            "saldo_livre": saldo_livre,
            "dias_restantes_mes": dias_restantes_mes,
            "saldo_livre_diario": saldo_livre_diario,
            "var_receitas_porcentagem": totais["var_receitas_porcentagem"],
            "var_despesas_porcentagem": totais["var_despesas_porcentagem"],
            "quantidade_transacoes": len(transacoes),
            "ultimas_transacoes": ultimas_transacoes,
            "proximos_vencimentos": proximos_vencimentos,
            "gastos_por_categoria": DashboardService._agrupar_gastos_por_categoria(despesas_com_categoria),
            "orcamentos": DashboardService._calcular_resumo_orcamentos(orcamentos_do_usuario, transacoes),
        }
