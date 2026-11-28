"""adiciona campos e tabela de gamificacao radar vivo

Revision ID: f3c8a1b2e4d0
Revises: 2b841a42f0e6
Create Date: 2026-11-28 13:48:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f3c8a1b2e4d0'
down_revision: Union[str, Sequence[str], None] = '2b841a42f0e6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('usuarios', sa.Column('xp_total', sa.Integer(), server_default='0', nullable=False))
    op.add_column('usuarios', sa.Column('nivel', sa.Integer(), server_default='1', nullable=False))
    op.add_column('usuarios', sa.Column('sequencia_atual', sa.Integer(), server_default='0', nullable=False))
    op.add_column('usuarios', sa.Column('melhor_sequencia', sa.Integer(), server_default='0', nullable=False))
    op.add_column('usuarios', sa.Column('ultimo_checkin_data', sa.Date(), nullable=True))

    op.create_table(
        'eventos_gamificacao',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('usuario_id', sa.Integer(), nullable=False),
        sa.Column('tipo_evento', sa.String(length=50), nullable=False),
        sa.Column('chave_unica', sa.String(length=120), nullable=False),
        sa.Column('xp_ganho', sa.Integer(), nullable=False),
        sa.Column('descricao', sa.String(length=180), nullable=False),
        sa.Column('criado_em', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=True),
        sa.ForeignKeyConstraint(['usuario_id'], ['usuarios.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('usuario_id', 'chave_unica', name='uq_gamificacao_usuario_chave'),
    )
    op.create_index(op.f('ix_eventos_gamificacao_id'), 'eventos_gamificacao', ['id'], unique=False)
    op.create_index(op.f('ix_eventos_gamificacao_usuario_id'), 'eventos_gamificacao', ['usuario_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_eventos_gamificacao_usuario_id'), table_name='eventos_gamificacao')
    op.drop_index(op.f('ix_eventos_gamificacao_id'), table_name='eventos_gamificacao')
    op.drop_table('eventos_gamificacao')

    op.drop_column('usuarios', 'ultimo_checkin_data')
    op.drop_column('usuarios', 'melhor_sequencia')
    op.drop_column('usuarios', 'sequencia_atual')
    op.drop_column('usuarios', 'nivel')
    op.drop_column('usuarios', 'xp_total')
