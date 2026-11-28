import calendar
from datetime import date
from decimal import Decimal
from sqlalchemy.orm import Session

from app.models.usuario_model import Usuario
from app.repositories.dashboard_repository import DashboardRepository

MESES_ABREV_PT = (
    "", "Jan", "Fev", "Mar", "Abr", "Mai", "Jun",
    "Jul", "Ago", "Set", "Out", "Nov", "Dez",
)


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

    @staticmethod
    def projecao(db: Session, usuario_logado: Usuario, quantidade_meses: int = 6) -> dict:
        """
        Projeta o fluxo de caixa para os próximos N meses a partir do próximo mês,
        acumulando progressivamente a partir do saldo_atual (já liquidado).
        """
        transacoes = DashboardRepository.listar_transacoes_do_usuario(db, usuario_logado.id)
        hoje = date.today()
        totais = DashboardService._calcular_totais_e_variacoes(transacoes, hoje)

        saldo_inicial = usuario_logado.saldo_inicial or Decimal("0.00")
        saldo_atual = saldo_inicial + totais["receitas_pagas"] - totais["despesas_pagas"]

        # Agrupa receitas/despesas (pagas + pendentes) por competência (ano, mês) para consulta O(1).
        agrupado_mensal: dict[tuple[int, int], dict[str, Decimal]] = {}
        for transacao in transacoes:
            chave = (transacao.data.year, transacao.data.month)
            if chave not in agrupado_mensal:
                agrupado_mensal[chave] = {
                    "receitas": Decimal("0.00"),
                    "despesas": Decimal("0.00"),
                    "recorrentes": Decimal("0.00"),
                    "parceladas": Decimal("0.00"),
                }

            bucket = agrupado_mensal[chave]
            if transacao.tipo == "receita":
                bucket["receitas"] += transacao.valor
            elif transacao.tipo == "despesa":
                bucket["despesas"] += transacao.valor
                if getattr(transacao, "is_recorrente", False) or getattr(transacao, "is_fixed", False):
                    bucket["recorrentes"] += transacao.valor
                if getattr(transacao, "is_parcelado", False):
                    bucket["parceladas"] += transacao.valor

        meses_projetados = []
        saldo_acumulado = saldo_atual
        meses_negativos = 0
        total_receitas_projecao = Decimal("0.00")
        total_despesas_projecao = Decimal("0.00")

        for deslocamento in range(1, quantidade_meses + 1):
            mes_total = hoje.month - 1 + deslocamento
            ano_proj = hoje.year + mes_total // 12
            mes_proj = mes_total % 12 + 1
            rotulo = f"{MESES_ABREV_PT[mes_proj]}/{str(ano_proj)[-2:]}"

            bucket = agrupado_mensal.get((ano_proj, mes_proj), {})
            receitas_previstas = bucket.get("receitas", Decimal("0.00"))
            despesas_previstas = bucket.get("despesas", Decimal("0.00"))
            despesas_recorrentes = bucket.get("recorrentes", Decimal("0.00"))
            despesas_parceladas = bucket.get("parceladas", Decimal("0.00"))

            saldo_mes = receitas_previstas - despesas_previstas
            saldo_acumulado += saldo_mes

            if saldo_acumulado < Decimal("0.00"):
                meses_negativos += 1

            total_receitas_projecao += receitas_previstas
            total_despesas_projecao += despesas_previstas

            meses_projetados.append({
                "mes": mes_proj,
                "ano": ano_proj,
                "rotulo": rotulo,
                "receitas_previstas": receitas_previstas,
                "despesas_previstas": despesas_previstas,
                "despesas_recorrentes": despesas_recorrentes,
                "despesas_parceladas": despesas_parceladas,
                "saldo_mes": saldo_mes,
                "saldo_acumulado_projetado": saldo_acumulado,
            })

        comprometimento_medio_mensal = (
            round(float((total_despesas_projecao / total_receitas_projecao) * 100), 2)
            if total_receitas_projecao > Decimal("0.00")
            else 0.0
        )

        return {
            "saldo_atual": saldo_atual,
            "meses": meses_projetados,
            "meses_negativos": meses_negativos,
            "comprometimento_medio_mensal": comprometimento_medio_mensal,
        }
