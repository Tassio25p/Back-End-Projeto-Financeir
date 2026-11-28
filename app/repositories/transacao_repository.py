from datetime import date

from sqlalchemy.orm import Session

from app.models.transacao_model import Transacao


class TransacaoRepository:
    """
    Repository de transações.

    Esta camada conversa diretamente com o banco de dados.
    Não colocamos regras de negócio aqui.
    """

    @staticmethod
    def criar(db: Session, transacao: Transacao):
        """
        Salva uma nova transação no banco.
        """
        db.add(transacao)
        db.commit()
        db.refresh(transacao)

        return transacao

    @staticmethod
    def listar_por_usuario(
        db: Session,
        usuario_id: int,
        data_inicio=None,
        data_fim=None,
        categoria_id=None,
        tipo=None,
        status=None,
        skip: int = 0,
        limit: int = 100
    ):
        """
        Lista transações de um usuário com suporte a paginação e filtros por data, tipo, categoria e status.
        """
        query = db.query(Transacao).filter(Transacao.usuario_id == usuario_id)

        if data_inicio:
            query = query.filter(Transacao.data >= data_inicio)

        if data_fim:
            query = query.filter(Transacao.data <= data_fim)

        if categoria_id:
            query = query.filter(Transacao.categoria_id == categoria_id)

        if tipo:
            query = query.filter(Transacao.tipo == tipo)

        if status:
            query = query.filter(Transacao.status == status)

        return (
            query.order_by(Transacao.data.desc(), Transacao.id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )



    @staticmethod
    def buscar_por_id_e_usuario(db: Session, transacao_id: int, usuario_id: int):
        """
        Busca uma transação específica, garantindo que ela pertence ao usuário logado.
        """
        return (
            db.query(Transacao)
            .filter(
                Transacao.id == transacao_id,
                Transacao.usuario_id == usuario_id
            )
            .first()
        )

    @staticmethod
    def atualizar(db: Session, transacao: Transacao, dados: dict):
        """
        Atualiza os campos de uma transação.
        """
        for campo, valor in dados.items():
            setattr(transacao, campo, valor)

        db.commit()
        db.refresh(transacao)

        return transacao

    @staticmethod
    def excluir(db: Session, transacao: Transacao):
        """
        Exclui uma transação do banco.
        """
        db.delete(transacao)
        db.commit()

        return None

    @staticmethod
    def listar_grupo_por_escopo(
        db: Session,
        usuario_id: int,
        grupo_parcela_id: str,
        data_referencia: date,
        escopo: str,
    ) -> list[Transacao]:
        """Lista transações do mesmo grupo respeitando o escopo ('esta_e_proximas' ou 'todas')."""
        query = db.query(Transacao).filter(
            Transacao.usuario_id == usuario_id,
            Transacao.grupo_parcela_id == grupo_parcela_id,
        )

        if escopo == "esta_e_proximas":
            query = query.filter(Transacao.data >= data_referencia)

        return query.order_by(Transacao.data.asc(), Transacao.id.asc()).all()

    @staticmethod
    def atualizar_em_lote(
        db: Session,
        transacao_principal: Transacao,
        transacoes_grupo: list[Transacao],
        dados_principal: dict,
        dados_lote: dict,
    ) -> Transacao:
        """Atualiza transação alvo e propaga apenas campos comuns para as demais do grupo."""
        for campo, valor in dados_principal.items():
            setattr(transacao_principal, campo, valor)

        for item in transacoes_grupo:
            if item.id == transacao_principal.id:
                continue
            for campo, valor in dados_lote.items():
                setattr(item, campo, valor)

        db.commit()
        db.refresh(transacao_principal)
        return transacao_principal

    @staticmethod
    def excluir_em_lote(db: Session, transacoes: list[Transacao]) -> int:
        """Exclui uma lista de transações em uma única transação de banco."""
        for transacao in transacoes:
            db.delete(transacao)
        db.commit()
        return len(transacoes)