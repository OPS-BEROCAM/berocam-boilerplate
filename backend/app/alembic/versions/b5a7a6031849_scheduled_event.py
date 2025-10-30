"""scheduled_event.py

Revision ID: b5a7a6031849
Revises: 5cb918a3e191
Create Date: 2025-09-23 12:14:30.296019

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mssql


# revision identifiers, used by Alembic.
revision = 'b5a7a6031849'
down_revision = '5cb918a3e191'
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.create_table(
        "scheduled_event",
        # 👇 UUID -> UNIQUEIDENTIFIER (con NEWID() si no lo generas en Python)
        sa.Column("id", mssql.UNIQUEIDENTIFIER, primary_key=True, nullable=False, server_default=sa.text("NEWID()")),
        sa.Column("run_date", sa.Date(), nullable=False),
        sa.Column("run_time", sa.Time(), nullable=True),
        sa.Column("event_type", sa.String(length=50), nullable=False),
        sa.Column("user_id", mssql.UNIQUEIDENTIFIER, nullable=False),
        sa.Column("payload", sa.Text(), nullable=True),  # VARCHAR(MAX)
        # 👇 BIT con default 0 (no 'false')
        sa.Column("sent", mssql.BIT, nullable=False, server_default=sa.text("0")),
        # opcional: DateTime vs DateTime2; si quieres precisión usa mssql.DATETIME2
        sa.Column("sent_at", sa.DateTime(timezone=False), nullable=True),
        sa.Column("empresa_id", mssql.UNIQUEIDENTIFIER, nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"], name="fk_scheduled_event_user"),
        sa.ForeignKeyConstraint(["empresa_id"], ["empresa.id"], name="fk_scheduled_event_empresa"),
    )

    op.create_index(
        "ix_scheduled_event_due",
        "scheduled_event",
        ["empresa_id", "sent", "run_date"],
        unique=False,
    )
    op.create_index(
        "ix_scheduled_event_user",
        "scheduled_event",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "ix_scheduled_event_event_type",
        "scheduled_event",
        ["event_type"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_scheduled_event_event_type", table_name="scheduled_event")
    op.drop_index("ix_scheduled_event_user", table_name="scheduled_event")
    op.drop_index("ix_scheduled_event_due", table_name="scheduled_event")
    op.drop_table("scheduled_event")