"""opcion/tramo elegido en detalle orden_servicio

Revision ID: 5cb918a3e191
Revises: afc006002b54
Create Date: 2025-09-22 14:39:52.351579

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mssql



# revision identifiers, used by Alembic.
revision = '5cb918a3e191'
down_revision = 'afc006002b54'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "detalle_orden_servicio",
        sa.Column("opcion_servicio_id", mssql.UNIQUEIDENTIFIER, nullable=True)
    )
    op.create_foreign_key(
        "fk_detalle_opcion",
        "detalle_orden_servicio", "opciones_servicio",
        ["opcion_servicio_id"], ["id"]
    )

def downgrade():
    op.drop_constraint("fk_detalle_opcion", "detalle_orden_servicio", type_="foreignkey")
    op.drop_column("detalle_orden_servicio", "opcion_servicio_id")