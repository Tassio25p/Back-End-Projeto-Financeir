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
    def resumo(db: Session, usuario_logado: Usuario):
        """
        Retorna o resumo financeiro do usuário logado.

        Calcula:
        - saldo (geral)
        - saldo_atual (Saldo inicial + receitas pagas - despesas pagas)
        - total_pendente_mes (soma das despesas pendentes do mês atual)
        - saldo_livre (saldo_atual - total_pendente_mes)
        - saldo_livre_diario (saldo_livre / dias_restantes_mes)
        - receitas e despesas totais
        - variação % em relação ao mês anterior
        - quantidade de transações
        - últimas transações
        - próximos vencimentos (radar de contas pendentes)
        - gastos por categoria
        - acompanhamento de orçamentos
        """

        transacoes = DashboardRepository.listar_transacoes_do_usuario(
            db,
            usuario_logado.id
        )

        total_receitas = Decimal("0.00")
        total_despesas = Decimal("0.00")
        receitas_pagas = Decimal("0.00")
        despesas_pagas = Decimal("0.00")
        total_pendente_mes = Decimal("0.00")

        hoje = date.today()
        ano_atual, mes_atual = hoje.year, hoje.month
        ano_ant = ano_atual - 1 if mes_atual == 1 else ano_atual
        mes_ant = 12 if mes_atual == 1 else mes_atual - 1

        rec_atual = Decimal("0.00")
        rec_ant = Decimal("0.00")
        desp_atual = Decimal("0.00")
        desp_ant = Decimal("0.00")

        for transacao in transacoes:
            status_tx = getattr(transacao, "status", "pago") or "pago"
            is_pago = status_tx == "pago"

            if transacao.tipo == "receita":
                total_receitas += transacao.valor
                if is_pago:
                    receitas_pagas += transacao.valor

                if transacao.data.year == ano_atual and transacao.data.month == mes_atual:
                    rec_atual += transacao.valor
                elif transacao.data.year == ano_ant and transacao.data.month == mes_ant:
                    rec_ant += transacao.valor

            if transacao.tipo == "despesa":
                total_despesas += transacao.valor
                if is_pago:
                    despesas_pagas += transacao.valor

                if transacao.data.year == ano_atual and transacao.data.month == mes_atual:
                    desp_atual += transacao.valor
                    if not is_pago:
                        total_pendente_mes += transacao.valor
                elif transacao.data.year == ano_ant and transacao.data.month == mes_ant:
                    desp_ant += transacao.valor

        var_receitas_porcentagem = (
            round(((rec_atual - rec_ant) / rec_ant) * 100, 2)
            if rec_ant > 0 else Decimal("0.00")
        )

        var_despesas_porcentagem = (
            round(((desp_atual - desp_ant) / desp_ant) * 100, 2)
            if desp_ant > 0 else Decimal("0.00")
        )

        saldo_inicial = usuario_logado.saldo_inicial or Decimal("0.00")
        saldo = saldo_inicial + total_receitas - total_despesas
        saldo_atual = saldo_inicial + receitas_pagas - despesas_pagas

        saldo_livre = saldo_atual - total_pendente_mes

        dias_no_mes = calendar.monthrange(ano_atual, mes_atual)[1]
        dias_restantes_mes = max(1, dias_no_mes - hoje.day + 1)

        saldo_livre_diario = round(saldo_livre / Decimal(str(dias_restantes_mes)), 2)

        # Pegamos apenas as 5 transações mais recentes com os dados da categoria
        ultimas_transacoes = DashboardRepository.listar_ultimas_transacoes_com_categoria(
            db,
            usuario_logado.id,
            limite=5
        )

        # Radar de vencimentos: próximas 5 contas pendentes
        proximos_vencimentos = DashboardRepository.listar_proximos_vencimentos_com_categoria(
            db,
            usuario_logado.id,
            limite=5
        )

        despesas_com_categoria = DashboardRepository.listar_despesas_com_categoria(
            db,
            usuario_logado.id
        )

        categorias_resumo = {}

        for item in despesas_com_categoria:
            nome = item.categoria

            if nome not in categorias_resumo:
                categorias_resumo[nome] = {
                    "categoria": nome,
                    "cor": item.cor,
                    "icone": item.icone,
                    "total": Decimal("0.00")
                }

            categorias_resumo[nome]["total"] += item.valor

        orcamentos_do_usuario = DashboardRepository.listar_orcamentos_com_categoria(
            db,
            usuario_logado.id
        )

        resumo_orcamentos = []

        for orcamento in orcamentos_do_usuario:
            gasto_atual = Decimal("0.00")

            # Somamos apenas despesas da mesma categoria, mês e ano do orçamento
            for transacao in transacoes:
                if (
                    transacao.tipo == "despesa"
                    and transacao.categoria_id == orcamento.categoria_id
                    and transacao.data.month == orcamento.mes
                    and transacao.data.year == orcamento.ano
                ):
                    gasto_atual += transacao.valor

            valor_restante = orcamento.valor_limite - gasto_atual

            if orcamento.valor_limite > 0:
                percentual_utilizado = round((gasto_atual / orcamento.valor_limite) * 100, 2)
            else:
                percentual_utilizado = Decimal("0.00")

            status = "dentro_do_limite"

            if gasto_atual > orcamento.valor_limite:
                status = "ultrapassado"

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
                "status": status
            })

        return {
            "saldo": saldo,
            "saldo_atual": saldo_atual,
            "total_receitas": total_receitas,
            "total_despesas": total_despesas,
            "total_pendente_mes": total_pendente_mes,
            "saldo_livre": saldo_livre,
            "dias_restantes_mes": dias_restantes_mes,
            "saldo_livre_diario": saldo_livre_diario,
            "var_receitas_porcentagem": Decimal(str(var_receitas_porcentagem)),
            "var_despesas_porcentagem": Decimal(str(var_despesas_porcentagem)),
            "quantidade_transacoes": len(transacoes),
            "ultimas_transacoes": ultimas_transacoes,
            "proximos_vencimentos": proximos_vencimentos,
            "gastos_por_categoria": list(categorias_resumo.values()),
            "orcamentos": resumo_orcamentos
        }
