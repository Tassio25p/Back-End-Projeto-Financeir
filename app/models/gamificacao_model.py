from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


class EventoGamificacao(Base):
    """Registra eventos idempotentes de ganho de XP na gamificação Radar Vivo."""

    __tablename__ = "eventos_gamificacao"
    __table_args__ = (
        UniqueConstraint("usuario_id", "chave_unica", name="uq_gamificacao_usuario_chave"),
    )

    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(
        Integer,
        ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tipo_evento = Column(String(50), nullable=False)
    chave_unica = Column(String(120), nullable=False)
    xp_ganho = Column(Integer, nullable=False)
    descricao = Column(String(180), nullable=False)
    criado_em = Column(DateTime(timezone=True), server_default=func.now())

    usuario = relationship("Usuario", back_populates="eventos_gamificacao")
