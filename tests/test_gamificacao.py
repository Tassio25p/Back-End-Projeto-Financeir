import unittest
from datetime import date, timedelta
from decimal import Decimal
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import (
    Usuario,
    Categoria,
    Transacao,
    MetaFinanceira,
    Orcamento,
    EventoGamificacao,
)


class TestGamificacaoModels(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(bind=self.engine)
        SessionLocal = sessionmaker(bind=self.engine)
        self.db = SessionLocal()

        self.usuario = Usuario(
            nome="Teste Radar",
            email="radar@teste.com",
            senha_hash="hash_fake",
        )
        self.db.add(self.usuario)
        self.db.commit()
        self.db.refresh(self.usuario)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_usuario_campos_gamificacao_padrao(self):
        self.assertEqual(self.usuario.xp_total, 0)
        self.assertEqual(self.usuario.nivel, 1)
        self.assertEqual(self.usuario.sequencia_atual, 0)
        self.assertEqual(self.usuario.melhor_sequencia, 0)
        self.assertIsNone(self.usuario.ultimo_checkin_data)

    def test_evento_gamificacao_chave_unica_por_usuario(self):
        evento1 = EventoGamificacao(
            usuario_id=self.usuario.id,
            tipo_evento="checkin_diario",
            chave_unica="checkin:2026-11-28",
            xp_ganho=15,
            descricao="Check-in diário do Radar Vivo",
        )
        self.db.add(evento1)
        self.db.commit()

        evento_duplicado = EventoGamificacao(
            usuario_id=self.usuario.id,
            tipo_evento="checkin_diario",
            chave_unica="checkin:2026-11-28",
            xp_ganho=15,
            descricao="Duplicado",
        )
        self.db.add(evento_duplicado)
        with self.assertRaises(IntegrityError):
            self.db.commit()
        self.db.rollback()


class TestGamificacaoServiceEIntegracao(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(bind=self.engine)
        SessionLocal = sessionmaker(bind=self.engine)
        self.db = SessionLocal()

        self.usuario = Usuario(
            nome="Tester",
            email="tester@radar.com",
            senha_hash="hash_fake",
        )
        self.db.add(self.usuario)
        self.db.commit()
        self.db.refresh(self.usuario)

        self.cat_despesa = Categoria(
            nome="Moradia",
            tipo="despesa",
            cor="#0d9488",
            icone="home",
            usuario_id=self.usuario.id,
        )
        self.db.add(self.cat_despesa)
        self.db.commit()
        self.db.refresh(self.cat_despesa)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_calculo_curva_niveis_e_patentes(self):
        from app.services.gamificacao_service import GamificacaoService

        nv1 = GamificacaoService.calcular_progresso_nivel(0)
        self.assertEqual(nv1["nivel"], 1)
        self.assertEqual(nv1["xp_no_nivel_atual"], 0)
        self.assertEqual(nv1["xp_necessario_nivel"], 100)

        nv2 = GamificacaoService.calcular_progresso_nivel(100)
        self.assertEqual(nv2["nivel"], 2)
        self.assertEqual(nv2["xp_no_nivel_atual"], 0)
        self.assertEqual(nv2["xp_necessario_nivel"], 200)

        nv3 = GamificacaoService.calcular_progresso_nivel(350)
        self.assertEqual(nv3["nivel"], 3)
        self.assertEqual(nv3["xp_no_nivel_atual"], 50)
        self.assertEqual(nv3["xp_necessario_nivel"], 300)

    def test_checkin_diario_idempotente_e_streak(self):
        from app.services.gamificacao_service import GamificacaoService

        hoje = date(2026, 11, 28)

        # Dia 1
        res1 = GamificacaoService.realizar_checkin(self.db, self.usuario, hoje=hoje)
        self.assertFalse(res1["ja_realizado_hoje"])
        self.assertEqual(res1["xp_ganho"], 15)
        self.assertEqual(res1["resumo"]["xp_total"], 15)
        self.assertEqual(res1["resumo"]["sequencia_atual"], 1)

        # Repetido no mesmo dia: idempotente
        res_dup = GamificacaoService.realizar_checkin(self.db, self.usuario, hoje=hoje)
        self.assertTrue(res_dup["ja_realizado_hoje"])
        self.assertEqual(res_dup["xp_ganho"], 0)
        self.assertEqual(res_dup["resumo"]["xp_total"], 15)
        self.assertEqual(res_dup["resumo"]["sequencia_atual"], 1)

        # Dia seguinte: incrementa streak
        res2 = GamificacaoService.realizar_checkin(
            self.db, self.usuario, hoje=hoje + timedelta(days=1)
        )
        self.assertEqual(res2["xp_ganho"], 15)
        self.assertEqual(res2["resumo"]["sequencia_atual"], 2)

    def test_streak_quebrada_exibe_zero_no_resumo_e_reinicia_para_um_no_checkin(self):
        from app.services.gamificacao_service import GamificacaoService

        self.usuario.sequencia_atual = 10
        self.usuario.melhor_sequencia = 10
        self.usuario.ultimo_checkin_data = date(2026, 11, 25)
        self.db.commit()

        hoje = date(2026, 11, 28)  # gap de 3 dias
        resumo = GamificacaoService.obter_resumo(self.db, self.usuario, hoje=hoje)
        self.assertEqual(resumo["sequencia_atual"], 0)
        self.assertEqual(resumo["melhor_sequencia"], 10)
        self.assertFalse(resumo["checkin_hoje_feito"])

        res_checkin = GamificacaoService.realizar_checkin(self.db, self.usuario, hoje=hoje)
        self.assertEqual(res_checkin["resumo"]["sequencia_atual"], 1)
        self.assertEqual(res_checkin["resumo"]["melhor_sequencia"], 10)

    def test_bonus_streak_sete_dias(self):
        from app.services.gamificacao_service import GamificacaoService

        hoje = date(2026, 11, 28)
        self.usuario.sequencia_atual = 6
        self.usuario.melhor_sequencia = 6
        self.usuario.ultimo_checkin_data = hoje - timedelta(days=1)
        self.db.commit()

        res = GamificacaoService.realizar_checkin(self.db, self.usuario, hoje=hoje)
        self.assertEqual(res["resumo"]["sequencia_atual"], 7)
        self.assertEqual(res["xp_ganho"], 65)  # +15 check-in + 50 marco de 7 dias

    def test_orcamento_saudavel_mes_anterior_fechado(self):
        from app.services.gamificacao_service import GamificacaoService

        hoje = date(2026, 11, 28)
        # Orçamento em outubro/2026 (mês anterior fechado) dentro do limite
        orc_out = Orcamento(
            mes=10,
            ano=2026,
            valor_limite=Decimal("1000.00"),
            usuario_id=self.usuario.id,
            categoria_id=self.cat_despesa.id,
        )
        gasto_out = Transacao(
            descricao="Aluguel Out",
            valor=Decimal("800.00"),
            tipo="despesa",
            data=date(2026, 10, 10),
            status="pago",
            usuario_id=self.usuario.id,
            categoria_id=self.cat_despesa.id,
        )
        self.db.add_all([orc_out, gasto_out])
        self.db.commit()

        resumo = GamificacaoService.obter_resumo(self.db, self.usuario, hoje=hoje)
        self.assertEqual(resumo["xp_total"], 100)
        # Chamar novamente não duplica
        resumo2 = GamificacaoService.obter_resumo(self.db, self.usuario, hoje=hoje)
        self.assertEqual(resumo2["xp_total"], 100)

    def test_orcamento_estourado_mes_anterior_nao_concede_xp(self):
        from app.services.gamificacao_service import GamificacaoService

        hoje = date(2026, 11, 28)
        orc_out = Orcamento(
            mes=10,
            ano=2026,
            valor_limite=Decimal("500.00"),
            usuario_id=self.usuario.id,
            categoria_id=self.cat_despesa.id,
        )
        gasto_out = Transacao(
            descricao="Aluguel Outubro",
            valor=Decimal("750.00"),
            tipo="despesa",
            data=date(2026, 10, 5),
            status="pago",
            usuario_id=self.usuario.id,
            categoria_id=self.cat_despesa.id,
        )
        self.db.add_all([orc_out, gasto_out])
        self.db.commit()

        resumo = GamificacaoService.obter_resumo(self.db, self.usuario, hoje=hoje)
        self.assertEqual(resumo["xp_total"], 0)

    def test_atualizar_transacao_pendente_para_pago_concede_xp_uma_vez(self):
        from app.schemas.transacao_schema import TransacaoUpdate
        from app.services.gamificacao_service import GamificacaoService
        from app.services.transacao_service import TransacaoService

        hoje = GamificacaoService.hoje_brasil()
        conta = Transacao(
            descricao="Energia",
            valor=Decimal("180.00"),
            tipo="despesa",
            data=hoje,
            data_vencimento=hoje + timedelta(days=3),
            status="pendente",
            usuario_id=self.usuario.id,
            categoria_id=self.cat_despesa.id,
        )
        self.db.add(conta)
        self.db.commit()
        self.db.refresh(conta)

        TransacaoService.atualizar(
            self.db, conta.id, TransacaoUpdate(status="pago"), self.usuario
        )
        self.db.refresh(self.usuario)
        self.assertEqual(self.usuario.xp_total, 25)

        TransacaoService.atualizar(
            self.db, conta.id, TransacaoUpdate(descricao="Energia Atualizada", status="pago"), self.usuario
        )
        self.db.refresh(self.usuario)
        self.assertEqual(self.usuario.xp_total, 25)

    def test_missao_orcamento_mes_atual_ignora_despesas_meses_futuros(self):
        from app.services.gamificacao_service import GamificacaoService

        hoje = date(2026, 11, 28)
        orc_nov = Orcamento(
            mes=11,
            ano=2026,
            valor_limite=Decimal("500.00"),
            usuario_id=self.usuario.id,
            categoria_id=self.cat_despesa.id,
        )
        gasto_nov = Transacao(
            descricao="Conta Novembro",
            valor=Decimal("300.00"),
            tipo="despesa",
            data=date(2026, 11, 10),
            status="pago",
            usuario_id=self.usuario.id,
            categoria_id=self.cat_despesa.id,
        )
        gasto_dez_futuro = Transacao(
            descricao="Parcela Dezembro",
            valor=Decimal("400.00"),
            tipo="despesa",
            data=date(2026, 12, 10),
            status="pendente",
            usuario_id=self.usuario.id,
            categoria_id=self.cat_despesa.id,
        )
        self.db.add_all([orc_nov, gasto_nov, gasto_dez_futuro])
        self.db.commit()

        resumo = GamificacaoService.obter_resumo(self.db, self.usuario, hoje=hoje)
        missao_orc = next(m for m in resumo["missoes_hoje"] if m["codigo"] == "orcamento_saudavel")
        self.assertTrue(missao_orc["concluida"])

    def test_erro_sqlalchemy_no_registro_evento_faz_rollback_sem_quebrar_sessao(self):
        from unittest.mock import patch
        from sqlalchemy.exc import OperationalError
        from app.services.gamificacao_service import GamificacaoService

        with patch.object(self.db, "commit", side_effect=OperationalError("stmt", {}, Exception("falha simulada"))):
            xp = GamificacaoService.tentar_registrar_evento(
                self.db,
                self.usuario,
                "checkin_diario",
                "checkin:2026-11-28",
                15,
                "Teste erro",
                commit=True,
            )
        self.assertEqual(xp, 0)
        # Sessão deve continuar utilizável após rollback (sem PendingRollbackError)
        usuario_recarregado = self.db.query(Usuario).filter(Usuario.id == self.usuario.id).first()
        self.assertIsNotNone(usuario_recarregado)
        self.assertEqual(usuario_recarregado.xp_total, 0)

    def test_criar_despesa_comum_ou_parcelada_nao_concede_xp(self):
        from app.schemas.transacao_schema import TransacaoCreate
        from app.services.transacao_service import TransacaoService

        hoje = date(2026, 11, 28)
        TransacaoService.criar(
            self.db,
            TransacaoCreate(
                descricao="Café",
                valor=Decimal("18.00"),
                tipo="despesa",
                data=hoje,
                categoria_id=self.cat_despesa.id,
                status="pago",
            ),
            self.usuario,
        )
        TransacaoService.criar(
            self.db,
            TransacaoCreate(
                descricao="Notebook 12x",
                valor=Decimal("3600.00"),
                tipo="despesa",
                data=hoje,
                categoria_id=self.cat_despesa.id,
                status="pago",
                is_parcelado=True,
                num_parcelas=12,
            ),
            self.usuario,
        )
        self.db.refresh(self.usuario)
        self.assertEqual(self.usuario.xp_total, 0)

    def test_toggle_status_pendente_para_pago_em_dia_concede_xp_uma_vez(self):
        from app.services.gamificacao_service import GamificacaoService
        from app.services.transacao_service import TransacaoService

        hoje = GamificacaoService.hoje_brasil()
        conta = Transacao(
            descricao="Internet",
            valor=Decimal("120.00"),
            tipo="despesa",
            data=hoje,
            data_vencimento=hoje + timedelta(days=2),
            status="pendente",
            usuario_id=self.usuario.id,
            categoria_id=self.cat_despesa.id,
        )
        self.db.add(conta)
        self.db.commit()
        self.db.refresh(conta)

        TransacaoService.toggle_status(self.db, conta.id, self.usuario)
        self.db.refresh(self.usuario)
        self.assertEqual(self.usuario.xp_total, 25)

        # Alterna para pendente e paga de novo -> não duplica XP
        TransacaoService.toggle_status(self.db, conta.id, self.usuario)
        TransacaoService.toggle_status(self.db, conta.id, self.usuario)
        self.db.refresh(self.usuario)
        self.assertEqual(self.usuario.xp_total, 25)

    def test_conta_vencida_nao_concede_xp_conta_em_dia(self):
        from app.services.gamificacao_service import GamificacaoService
        from app.services.transacao_service import TransacaoService

        hoje = GamificacaoService.hoje_brasil()
        atrasada = Transacao(
            descricao="Boleto Atrasado",
            valor=Decimal("100.00"),
            tipo="despesa",
            data=hoje - timedelta(days=5),
            data_vencimento=hoje - timedelta(days=1),
            status="pendente",
            usuario_id=self.usuario.id,
            categoria_id=self.cat_despesa.id,
        )
        self.db.add(atrasada)
        self.db.commit()
        self.db.refresh(atrasada)

        TransacaoService.toggle_status(self.db, atrasada.id, self.usuario)
        self.db.refresh(self.usuario)
        self.assertEqual(self.usuario.xp_total, 0)

    def test_importacao_e_aporte_meta_concedem_xp_sem_farm(self):
        from app.schemas.importacao_schema import ConfirmarImportacaoRequest, ItemImportacaoConfirmar
        from app.schemas.meta_schema import MetaUpdate
        from app.services.importacao_service import ImportacaoService
        from app.services.meta_service import MetaService
        from app.services.gamificacao_service import GamificacaoService

        hoje = GamificacaoService.hoje_brasil()

        ImportacaoService.confirmar_importacao(
            self.db,
            ConfirmarImportacaoRequest(
                itens=[
                    ItemImportacaoConfirmar(
                        descricao="Supermercado",
                        valor=Decimal("150.00"),
                        tipo="despesa",
                        data=hoje,
                        metodo_pagamento="Pix",
                        categoria_id=self.cat_despesa.id,
                    )
                ]
            ),
            self.usuario,
        )
        self.db.refresh(self.usuario)
        self.assertEqual(self.usuario.xp_total, 30)

        # Segunda importação no mesmo dia não soma mais +30
        ImportacaoService.confirmar_importacao(
            self.db,
            ConfirmarImportacaoRequest(
                itens=[
                    ItemImportacaoConfirmar(
                        descricao="Padaria",
                        valor=Decimal("20.00"),
                        tipo="despesa",
                        data=hoje,
                        metodo_pagamento="Pix",
                        categoria_id=self.cat_despesa.id,
                    )
                ]
            ),
            self.usuario,
        )
        self.db.refresh(self.usuario)
        self.assertEqual(self.usuario.xp_total, 30)

        meta = MetaFinanceira(
            titulo="Reserva",
            valor_alvo=Decimal("5000.00"),
            valor_atual=Decimal("100.00"),
            usuario_id=self.usuario.id,
        )
        self.db.add(meta)
        self.db.commit()
        self.db.refresh(meta)

        MetaService.atualizar(
            self.db,
            meta.id,
            MetaUpdate(valor_atual=Decimal("250.00")),
            self.usuario,
        )
        self.db.refresh(self.usuario)
        self.assertEqual(self.usuario.xp_total, 65)  # 30 + 35

        # Novo micro-aporte no mesmo dia na mesma meta não duplica
        MetaService.atualizar(
            self.db,
            meta.id,
            MetaUpdate(valor_atual=Decimal("260.00")),
            self.usuario,
        )
        self.db.refresh(self.usuario)
        self.assertEqual(self.usuario.xp_total, 65)


if __name__ == "__main__":
    unittest.main()
