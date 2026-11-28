import logging
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Optional
from zoneinfo import ZoneInfo

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.gamificacao_model import EventoGamificacao
from app.models.meta_model import MetaFinanceira
from app.models.orcamento_model import Orcamento
from app.models.transacao_model import Transacao
from app.models.usuario_model import Usuario

logger = logging.getLogger(__name__)

FUSO_BRASIL = ZoneInfo("America/Sao_Paulo")

XP_CHECKIN_DIARIO = 15
XP_BONUS_STREAK_7_DIAS = 50
XP_CONTA_EM_DIA = 25
XP_IMPORTACAO_EXTRATO = 30
XP_APORTE_META = 35
XP_ORCAMENTO_SAUDAVEL = 100


class GamificacaoService:
    """Regras de negócio do sistema de gamificação Radar Vivo (XP, Nível e Sequência)."""

    @staticmethod
    def hoje_brasil() -> date:
        """Retorna a data civil atual no fuso de Brasília (America/Sao_Paulo)."""
        return datetime.now(FUSO_BRASIL).date()

    @staticmethod
    def titulo_por_nivel(nivel: int) -> str:
        """Retorna a patente temática correspondente ao nível."""
        if nivel <= 1:
            return "Observador"
        if nivel <= 3:
            return "Atento"
        if nivel <= 5:
            return "Guardião do Caixa"
        if nivel <= 7:
            return "Estrategista"
        if nivel <= 9:
            return "Arquiteto Financeiro"
        return "Mestre do Fluxo"

    @staticmethod
    def calcular_progresso_nivel(xp_total: int) -> dict:
        """
        Calcula nível, patente e faixa de XP para o próximo nível.

        Curva: cada nível `n` exige `100 * n` XP para avançar (100, 200, 300...).
        """
        xp_seguro = max(0, int(xp_total or 0))
        nivel = 1
        xp_inicio_nivel = 0

        while True:
            xp_necessario = 100 * nivel
            if xp_seguro < xp_inicio_nivel + xp_necessario:
                break
            xp_inicio_nivel += xp_necessario
            nivel += 1

        xp_necessario_nivel = 100 * nivel
        xp_no_nivel_atual = xp_seguro - xp_inicio_nivel
        xp_proximo_nivel = xp_inicio_nivel + xp_necessario_nivel
        progresso_percentual = min(
            100,
            int(round((xp_no_nivel_atual / xp_necessario_nivel) * 100))
            if xp_necessario_nivel > 0
            else 0,
        )

        return {
            "xp_total": xp_seguro,
            "nivel": nivel,
            "titulo_nivel": GamificacaoService.titulo_por_nivel(nivel),
            "xp_inicio_nivel": xp_inicio_nivel,
            "xp_proximo_nivel": xp_proximo_nivel,
            "xp_no_nivel_atual": xp_no_nivel_atual,
            "xp_necessario_nivel": xp_necessario_nivel,
            "progresso_percentual": progresso_percentual,
        }

    @staticmethod
    def _persistir_evento_e_atualizar_usuario(
        db: Session,
        usuario: Usuario,
        tipo_evento: str,
        chave_unica: str,
        xp_ganho: int,
        descricao: str,
    ) -> None:
        novo_evento = EventoGamificacao(
            usuario_id=usuario.id,
            tipo_evento=tipo_evento,
            chave_unica=chave_unica,
            xp_ganho=xp_ganho,
            descricao=descricao[:180],
        )
        db.add(novo_evento)
        db.flush()

        db.query(Usuario).filter(Usuario.id == usuario.id).update(
            {Usuario.xp_total: func.coalesce(Usuario.xp_total, 0) + xp_ganho},
            synchronize_session=False,
        )
        db.refresh(usuario)
        progresso = GamificacaoService.calcular_progresso_nivel(usuario.xp_total)
        usuario.nivel = progresso["nivel"]
        db.flush()

    @staticmethod
    def tentar_registrar_evento(
        db: Session,
        usuario: Usuario,
        tipo_evento: str,
        chave_unica: str,
        xp_ganho: int,
        descricao: str,
        commit: bool = True,
    ) -> int:
        """
        Registra um evento de XP de forma idempotente (1x por chave_unica por usuário).

        Retorna o XP concedido (0 se o evento já existir ou em caso de erro não crítico).
        """
        if not usuario or xp_ganho <= 0:
            return 0

        try:
            existente = (
                db.query(EventoGamificacao.id)
                .filter(
                    EventoGamificacao.usuario_id == usuario.id,
                    EventoGamificacao.chave_unica == chave_unica,
                )
                .first()
            )
            if existente:
                return 0

            if commit:
                GamificacaoService._persistir_evento_e_atualizar_usuario(
                    db, usuario, tipo_evento, chave_unica, xp_ganho, descricao
                )
                db.commit()
                db.refresh(usuario)
            else:
                with db.begin_nested():
                    GamificacaoService._persistir_evento_e_atualizar_usuario(
                        db, usuario, tipo_evento, chave_unica, xp_ganho, descricao
                    )

            return xp_ganho
        except IntegrityError:
            if commit:
                db.rollback()
            return 0
        except SQLAlchemyError as exc:
            db.rollback()
            logger.warning("Falha ao registrar evento de gamificação '%s': %s", chave_unica, exc)
            return 0

    @staticmethod
    def _mes_anterior(referencia: date) -> tuple[int, int]:
        if referencia.month == 1:
            return referencia.year - 1, 12
        return referencia.year, referencia.month - 1

    @staticmethod
    def avaliar_orcamento_saudavel_mes_anterior(
        db: Session,
        usuario: Usuario,
        hoje: date,
    ) -> int:
        """
        Concede +100 XP se o mês anterior encerrado tinha >= 1 orçamento e nenhum excedido.
        """
        ano_ant, mes_ant = GamificacaoService._mes_anterior(hoje)
        chave = f"orcamento_saudavel:{ano_ant:04d}-{mes_ant:02d}"

        ja_premiado = (
            db.query(EventoGamificacao.id)
            .filter(
                EventoGamificacao.usuario_id == usuario.id,
                EventoGamificacao.chave_unica == chave,
            )
            .first()
        )
        if ja_premiado:
            return 0

        orcamentos = (
            db.query(Orcamento)
            .filter(
                Orcamento.usuario_id == usuario.id,
                Orcamento.ano == ano_ant,
                Orcamento.mes == mes_ant,
            )
            .all()
        )
        if not orcamentos:
            return 0

        inicio_mes = date(ano_ant, mes_ant, 1)
        if mes_ant == 12:
            proximo_mes = date(ano_ant + 1, 1, 1)
        else:
            proximo_mes = date(ano_ant, mes_ant + 1, 1)

        gastos_rows = (
            db.query(
                Transacao.categoria_id,
                func.coalesce(func.sum(Transacao.valor), 0).label("total"),
            )
            .filter(
                Transacao.usuario_id == usuario.id,
                Transacao.tipo == "despesa",
                Transacao.data >= inicio_mes,
                Transacao.data < proximo_mes,
            )
            .group_by(Transacao.categoria_id)
            .all()
        )
        gastos_por_categoria = {row.categoria_id: Decimal(str(row.total or 0)) for row in gastos_rows}

        todos_no_limite = all(
            gastos_por_categoria.get(orc.categoria_id, Decimal("0")) <= Decimal(str(orc.valor_limite))
            for orc in orcamentos
        )
        if not todos_no_limite:
            return 0

        return GamificacaoService.tentar_registrar_evento(
            db=db,
            usuario=usuario,
            tipo_evento="mes_orcamento_saudavel",
            chave_unica=chave,
            xp_ganho=XP_ORCAMENTO_SAUDAVEL,
            descricao=f"Orçamentos de {mes_ant:02d}/{ano_ant} fechados dentro do limite",
            commit=True,
        )

    @staticmethod
    def _sequencia_efetiva(usuario: Usuario, hoje: date) -> int:
        """Retorna 0 se a sequência foi quebrada (lacuna >= 2 dias), antes mesmo do check-in."""
        ultimo = usuario.ultimo_checkin_data
        if ultimo is None:
            return 0
        if ultimo < hoje - timedelta(days=1):
            return 0
        return int(usuario.sequencia_atual or 0)

    @staticmethod
    def _montar_missoes(db: Session, usuario: Usuario, hoje: date, checkin_feito: bool) -> list[dict]:
        """Monta a lista enxuta de missões de vigilância acionáveis para o dia/mês."""
        pendencias_no_prazo = (
            db.query(func.count(Transacao.id))
            .filter(
                Transacao.usuario_id == usuario.id,
                Transacao.tipo == "despesa",
                Transacao.status == "pendente",
                func.coalesce(Transacao.data_vencimento, Transacao.data) >= hoje,
            )
            .scalar()
            or 0
        )

        # Verifica orçamentos do mês atual em andamento
        orcamentos_mes = (
            db.query(Orcamento)
            .filter(
                Orcamento.usuario_id == usuario.id,
                Orcamento.ano == hoje.year,
                Orcamento.mes == hoje.month,
            )
            .all()
        )
        inicio_mes_atual = date(hoje.year, hoje.month, 1)
        if hoje.month == 12:
            proximo_mes_atual = date(hoje.year + 1, 1, 1)
        else:
            proximo_mes_atual = date(hoje.year, hoje.month + 1, 1)

        gastos_mes_rows = (
            db.query(
                Transacao.categoria_id,
                func.coalesce(func.sum(Transacao.valor), 0).label("total"),
            )
            .filter(
                Transacao.usuario_id == usuario.id,
                Transacao.tipo == "despesa",
                Transacao.data >= inicio_mes_atual,
                Transacao.data < proximo_mes_atual,
            )
            .group_by(Transacao.categoria_id)
            .all()
        )
        gastos_mes = {row.categoria_id: Decimal(str(row.total or 0)) for row in gastos_mes_rows}
        estourados_mes = sum(
            1
            for orc in orcamentos_mes
            if gastos_mes.get(orc.categoria_id, Decimal("0")) > Decimal(str(orc.valor_limite))
        )

        aporte_hoje_feito = bool(
            db.query(EventoGamificacao.id)
            .filter(
                EventoGamificacao.usuario_id == usuario.id,
                EventoGamificacao.tipo_evento == "aporte_meta",
                EventoGamificacao.chave_unica.like(f"%:{hoje.isoformat()}"),
            )
            .first()
        )
        metas_ativas = (
            db.query(func.count(MetaFinanceira.id))
            .filter(
                MetaFinanceira.usuario_id == usuario.id,
                MetaFinanceira.status == "ativa",
            )
            .scalar()
            or 0
        )

        desc_contas = (
            f"Você tem {pendencias_no_prazo} conta(s) pendente(s) no prazo para acompanhar."
            if pendencias_no_prazo > 0
            else "Nenhuma conta pendente a vencer no momento."
        )

        if not orcamentos_mes:
            desc_orcamento = "Defina pelo menos 1 orçamento neste mês para concorrer ao bônus na virada."
            orcamento_ok = False
        elif estourados_mes == 0:
            desc_orcamento = f"Todos os {len(orcamentos_mes)} orçamento(s) do mês estão dentro do teto (+100 XP ao virar o mês)."
            orcamento_ok = True
        else:
            desc_orcamento = f"{estourados_mes} orçamento(s) ultrapassaram o limite neste mês."
            orcamento_ok = False

        desc_meta = (
            "Aporte registrado hoje em uma meta ativa!"
            if aporte_hoje_feito
            else (
                "Atualize o valor guardado em uma meta ativa hoje."
                if metas_ativas > 0
                else "Crie uma meta financeira e comece a guardar."
            )
        )

        return [
            {
                "codigo": "checkin_diario",
                "titulo": "Conferir o radar financeiro hoje",
                "descricao": "Revise seu saldo livre e confirme o check-in diário.",
                "xp_recompensa": XP_CHECKIN_DIARIO,
                "concluida": checkin_feito,
                "rota_destino": "/dashboard",
            },
            {
                "codigo": "conta_em_dia",
                "titulo": "Quitar contas pendentes no prazo",
                "descricao": desc_contas,
                "xp_recompensa": XP_CONTA_EM_DIA,
                "concluida": pendencias_no_prazo == 0,
                "rota_destino": "/transacoes",
            },
            {
                "codigo": "orcamento_saudavel",
                "titulo": "Orçamentos do mês dentro do limite",
                "descricao": desc_orcamento,
                "xp_recompensa": XP_ORCAMENTO_SAUDAVEL,
                "concluida": orcamento_ok,
                "rota_destino": "/orcamentos",
            },
            {
                "codigo": "aporte_meta",
                "titulo": "Alimentar uma meta financeira",
                "descricao": desc_meta,
                "xp_recompensa": XP_APORTE_META,
                "concluida": aporte_hoje_feito,
                "rota_destino": "/metas",
            },
        ]

    @staticmethod
    def obter_resumo(db: Session, usuario: Usuario, hoje: Optional[date] = None) -> dict:
        """Retorna o resumo completo de gamificação do usuário."""
        data_ref = hoje or GamificacaoService.hoje_brasil()

        GamificacaoService.avaliar_orcamento_saudavel_mes_anterior(db, usuario, data_ref)

        progresso = GamificacaoService.calcular_progresso_nivel(usuario.xp_total)
        checkin_hoje_feito = usuario.ultimo_checkin_data == data_ref
        sequencia_efetiva = GamificacaoService._sequencia_efetiva(usuario, data_ref)

        ultimos_eventos = (
            db.query(EventoGamificacao)
            .filter(EventoGamificacao.usuario_id == usuario.id)
            .order_by(EventoGamificacao.criado_em.desc(), EventoGamificacao.id.desc())
            .limit(5)
            .all()
        )

        return {
            **progresso,
            "sequencia_atual": sequencia_efetiva,
            "melhor_sequencia": int(usuario.melhor_sequencia or 0),
            "checkin_hoje_feito": checkin_hoje_feito,
            "missoes_hoje": GamificacaoService._montar_missoes(
                db, usuario, data_ref, checkin_hoje_feito
            ),
            "ultimos_eventos": ultimos_eventos,
        }

    @staticmethod
    def realizar_checkin(db: Session, usuario: Usuario, hoje: Optional[date] = None) -> dict:
        """Executa o check-in diário de vigilância financeira (idempotente por dia)."""
        data_ref = hoje or GamificacaoService.hoje_brasil()
        GamificacaoService.avaliar_orcamento_saudavel_mes_anterior(db, usuario, data_ref)

        if usuario.ultimo_checkin_data == data_ref:
            return {
                "ja_realizado_hoje": True,
                "xp_ganho": 0,
                "subiu_nivel": False,
                "resumo": GamificacaoService.obter_resumo(db, usuario, hoje=data_ref),
            }

        nivel_antes = GamificacaoService.calcular_progresso_nivel(usuario.xp_total)["nivel"]

        if usuario.ultimo_checkin_data == data_ref - timedelta(days=1):
            nova_sequencia = int(usuario.sequencia_atual or 0) + 1
        else:
            nova_sequencia = 1

        usuario.sequencia_atual = nova_sequencia
        usuario.melhor_sequencia = max(int(usuario.melhor_sequencia or 0), nova_sequencia)
        usuario.ultimo_checkin_data = data_ref

        xp_ganho = GamificacaoService.tentar_registrar_evento(
            db=db,
            usuario=usuario,
            tipo_evento="checkin_diario",
            chave_unica=f"checkin:{data_ref.isoformat()}",
            xp_ganho=XP_CHECKIN_DIARIO,
            descricao="Check-in diário do Radar Vivo",
            commit=False,
        )

        if nova_sequencia > 0 and nova_sequencia % 7 == 0:
            xp_ganho += GamificacaoService.tentar_registrar_evento(
                db=db,
                usuario=usuario,
                tipo_evento="bonus_sequencia",
                chave_unica=f"streak_marco:{data_ref.isoformat()}",
                xp_ganho=XP_BONUS_STREAK_7_DIAS,
                descricao=f"Marco de {nova_sequencia} dias consecutivos no controle!",
                commit=False,
            )

        db.commit()
        db.refresh(usuario)

        resumo = GamificacaoService.obter_resumo(db, usuario, hoje=data_ref)
        subiu_nivel = resumo["nivel"] > nivel_antes

        return {
            "ja_realizado_hoje": False,
            "xp_ganho": xp_ganho,
            "subiu_nivel": subiu_nivel,
            "resumo": resumo,
        }
