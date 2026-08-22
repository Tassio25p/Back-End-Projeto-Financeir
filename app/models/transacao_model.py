from sqlalchemy import Column, Integer, String, Numeric, Date, DateTime, ForeignKey, Boolean
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


class Transacao(Base):
    __tablename__ = "transacoes"

    id = Column(Integer, primary_key=True, index=True)

    # Descrição da movimentação financeira
    descricao = Column(String(150), nullable=False)

    # Valor da transação. Numeric é melhor para dinheiro do que Float
    valor = Column(Numeric(10, 2), nullable=False)

    # Tipo: receita ou despesa
    tipo = Column(String(20), nullable=False)

    # Data em que a transação aconteceu
    data = Column(Date, nullable=False)

    # Exemplo: Pix, Cartão, Dinheiro, Boleto
    metodo_pagamento = Column(String(50), nullable=True)

    # Campo opcional para observações
    observacao = Column(String(255), nullable=True)

    # Transação recorrente (fixa mensal) ou parcelada
    is_recorrente = Column(Boolean, nullable=False, server_default="false", default=False)
    is_fixed = Column(Boolean, nullable=False, server_default="false", default=False)
    is_parcelado = Column(Boolean, nullable=False, server_default="false", default=False)
    num_parcelas = Column(Integer, nullable=True)
    parcela_atual = Column(Integer, nullable=True)
    grupo_parcela_id = Column(String(50), nullable=True)

    # Status: pago ou pendente
    status = Column(String(20), nullable=False, server_default="pago", default="pago")

    # Data de vencimento da conta/conta fixa
    data_vencimento = Column(Date, nullable=True)

    # Liga a transação ao usuário
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False)


    # Liga a transação a uma categoria
    categoria_id = Column(Integer, ForeignKey("categorias.id"), nullable=False)

    criado_em = Column(DateTime(timezone=True), server_default=func.now())
    atualizado_em = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relacionamentos
    usuario = relationship("Usuario", back_populates="transacoes")
    categoria = relationship("Categoria", back_populates="transacoes")