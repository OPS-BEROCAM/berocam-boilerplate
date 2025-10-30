"""añadir accion de usuario a la tabla de eventos

Revision ID: f67f2585eeb3
Revises: b5a7a6031849
Create Date: 2025-09-23 17:33:27.977814

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'f67f2585eeb3'
down_revision = 'b5a7a6031849'
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.add_column("scheduled_event", sa.Column("user_action", sa.String(20), nullable=True))
    op.add_column("scheduled_event", sa.Column("action_at", sa.DateTime(), nullable=True))
    # opcional: desde qué canal llegó la acción (email/web/whatsapp)
    op.add_column("scheduled_event", sa.Column("action_channel", sa.String(20), nullable=True))

def downgrade() -> None:
    op.drop_column("scheduled_event", "action_channel")
    op.drop_column("scheduled_event", "action_at")
    op.drop_column("scheduled_event", "user_action")