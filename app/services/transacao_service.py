import calendar
import uuid
from datetime import date
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.transacao_model import Transacao
from app.models.usuario_model import Usuario
from app.repositories.transacao_repository import TransacaoRepository
from app.schemas.transacao_schema import TransacaoCreate, TransacaoUpdate
from app.services.categoria_service import CategoriaService


class TransacaoService:
    """
    Service de transações.

    Esta camada valida regras de negócio antes de criar,
    editar, listar ou excluir transações.
    """

    TIPOS_VALIDOS = ["receita", "despesa"]

    @staticmethod
    def validar_tipo(tipo: str):
        """
        Garante que o tipo seja receita ou despesa.
        """
        if tipo not in TransacaoService.TIPOS_VALIDOS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tipo inválido. Use 'receita' ou 'despesa'."
            )

    @staticmethod
    def validar_valor(valor):
        """
        Garante que o valor seja maior que zero.
        """
        if valor <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="O valor da transação deve ser maior que zero."
            )

    @staticmethod
    def validar_categoria(db: Session, categoria_id: int, usuario_logado: Usuario):
        """
        Garante que a categoria existe e pertence ao usuário logado.
        """
        return CategoriaService.buscar_por_id(db, categoria_id, usuario_logado)

    @staticmethod
    def _calcular_data_parcela(data_inicial: date, deslocamento_meses: int) -> date:
        """Calcula a data da parcela somando meses e limitando o dia ao último dia válido do mês."""
        mes_total = data_inicial.month - 1 + deslocamento_meses
        ano_parcela = data_inicial.year + mes_total // 12
        mes_parcela = mes_total % 12 + 1
        dia_parcela = min(data_inicial.day, calendar.monthrange(ano_parcela, mes_parcela)[1])
        return date(ano_parcela, mes_parcela, dia_parcela)

    @staticmethod
    def criar(db: Session, dados: TransacaoCreate, usuario_logado: Usuario):
        """
        Cria uma nova transação ou um grupo de transações parceladas.
        """

        TransacaoService.validar_tipo(dados.tipo)
        TransacaoService.validar_valor(dados.valor)
        TransacaoService.validar_categoria(db, dados.categoria_id, usuario_logado)

        status_transacao = dados.status or "pago"
        data_vencimento = dados.data_vencimento or dados.data
        eh_fixa = dados.is_fixed or False

        if dados.is_parcelado and dados.num_parcelas and dados.num_parcelas > 1:
            grupo_id = f"group_{uuid.uuid4().hex[:12]}"
            num_parcelas = dados.num_parcelas
            valor_parcela = round(dados.valor / num_parcelas, 2)
            primeira_transacao = None

            for indice_parcela in range(num_parcelas):
                data_parcela = TransacaoService._calcular_data_parcela(dados.data, indice_parcela)

                parcela = Transacao(
                    descricao=f"{dados.descricao} ({indice_parcela + 1}/{num_parcelas})",
                    valor=valor_parcela,
                    tipo=dados.tipo,
                    data=data_parcela,
                    metodo_pagamento=dados.metodo_pagamento,
                    observacao=dados.observacao,
                    is_recorrente=False,
                    is_fixed=eh_fixa,
                    is_parcelado=True,
                    num_parcelas=num_parcelas,
                    parcela_atual=indice_parcela + 1,
                    grupo_parcela_id=grupo_id,
                    status=status_transacao,
                    data_vencimento=data_parcela,
                    usuario_id=usuario_logado.id,
                    categoria_id=dados.categoria_id
                )
                if indice_parcela == 0:
                    primeira_transacao = TransacaoRepository.criar(db, parcela)
                else:
                    db.add(parcela)

            db.commit()
            return primeira_transacao

        nova_transacao = Transacao(
            descricao=dados.descricao,
            valor=dados.valor,
            tipo=dados.tipo,
            data=dados.data,
            metodo_pagamento=dados.metodo_pagamento,
            observacao=dados.observacao,
            is_recorrente=dados.is_recorrente or False,
            is_fixed=eh_fixa,
            is_parcelado=False,
            num_parcelas=None,
            parcela_atual=None,
            grupo_parcela_id=None,
            status=status_transacao,
            data_vencimento=data_vencimento,
            usuario_id=usuario_logado.id,
            categoria_id=dados.categoria_id
        )
        return TransacaoRepository.criar(db, nova_transacao)

    @staticmethod
    def listar(
        db: Session,
        usuario_logado: Usuario,
        data_inicio=None,
        data_fim=None,
        categoria_id=None,
        tipo=None,
        status=None,
        skip: int = 0,
        limit: int = 100
    ):
        """
        Lista transações do usuário logado com suporte a busca filtrada e paginação.
        """
        return TransacaoRepository.listar_por_usuario(
            db=db,
            usuario_id=usuario_logado.id,
            data_inicio=data_inicio,
            data_fim=data_fim,
            categoria_id=categoria_id,
            tipo=tipo,
            status=status,
            skip=skip,
            limit=limit
        )

    @staticmethod
    def toggle_status(db: Session, transacao_id: int, usuario_logado: Usuario):
        """
        Alterna o status de uma transação entre 'pago' e 'pendente'.
        """
        transacao = TransacaoService.buscar_por_id(db, transacao_id, usuario_logado)
        novo_status = "pendente" if transacao.status == "pago" else "pago"
        return TransacaoRepository.atualizar(db, transacao, {"status": novo_status})



    @staticmethod
    def buscar_por_id(db: Session, transacao_id: int, usuario_logado: Usuario):
        """
        Busca uma transação específica do usuário logado.
        """
        transacao = TransacaoRepository.buscar_por_id_e_usuario(
            db,
            transacao_id,
            usuario_logado.id
        )

        if not transacao:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Transação não encontrada."
            )

        return transacao

    @staticmethod
    def atualizar(
        db: Session,
        transacao_id: int,
        dados: TransacaoUpdate,
        usuario_logado: Usuario
    ):
        """
        Atualiza uma transação do usuário logado.
        """
        transacao = TransacaoService.buscar_por_id(
            db,
            transacao_id,
            usuario_logado
        )

        dados_atualizados = dados.model_dump(exclude_unset=True)

        if "tipo" in dados_atualizados:
            TransacaoService.validar_tipo(dados_atualizados["tipo"])

        if "valor" in dados_atualizados:
            TransacaoService.validar_valor(dados_atualizados["valor"])

        if "categoria_id" in dados_atualizados:
            TransacaoService.validar_categoria(
                db,
                dados_atualizados["categoria_id"],
                usuario_logado
            )

        return TransacaoRepository.atualizar(
            db,
            transacao,
            dados_atualizados
        )

    @staticmethod
    def excluir(db: Session, transacao_id: int, usuario_logado: Usuario):
        """
        Exclui uma transação do usuário logado.
        """
        transacao = TransacaoService.buscar_por_id(
            db,
            transacao_id,
            usuario_logado
        )

        TransacaoRepository.excluir(db, transacao)

        return {
            "mensagem": "Transação excluída com sucesso."
        }