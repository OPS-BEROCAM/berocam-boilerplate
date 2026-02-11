from app.crud import crud_workflow
from app.schemas.workflow import WorkflowCreate

WORKFLOW_SEED: list[WorkflowCreate] = [
    WorkflowCreate(procedure="crear:orden", flags=["fecha_hora_no_disponible"], priority=2, next_step="crear:orden:fechahora"),
    WorkflowCreate(procedure="crear:orden", flags=["non_confirmed_crear_cotizacion"], priority=3, next_step="crear:orden:quotation"),
    WorkflowCreate(procedure="crear:orden", flags=["without_address_selected"], priority=4, next_step="crear:orden:address"),
    WorkflowCreate(procedure="crear:orden", flags=["without_user_contact"], priority=1, next_step="crear:orden:contact"),
    WorkflowCreate(procedure="crear:orden", flags=["account_not_selected"], priority=0, next_step="crear:orden:account"),
    WorkflowCreate(procedure="crear:orden", flags=["confirmed_crear_cotizacion", "account_selected","address_selected","fecha_hora_disponible"], priority=5, next_step="crear:orden:execute"),
    WorkflowCreate(procedure="actualizar:orden", flags=["without_orders"], priority=3, next_step="actualizar:orden:no_orders"),
    WorkflowCreate(procedure="actualizar:orden", flags=["with_orders", "without_order_selected"], priority=2, next_step="actualizar:orden:seleccionar"),
    WorkflowCreate(procedure="actualizar:orden", flags=["order_selected"], priority=1, next_step="actualizar:orden:ejecutar"),
    WorkflowCreate(procedure="eliminar:orden", flags=["without_orders"], priority=3, next_step="eliminar:orden:no_orders"),
    WorkflowCreate(procedure="eliminar:orden", flags=["with_orders", "without_order_selected"], priority=2, next_step="eliminar:orden:seleccionar"),
    WorkflowCreate(procedure="eliminar:orden", flags=["order_selected"], priority=1, next_step="eliminar:orden:ejecutar", mandatory_tools=["eliminar_orden_tool"]),
    WorkflowCreate(procedure="eliminar:acceso", flags=["with_accesses", "without_access_selected"], priority=2, next_step="eliminar:acceso:seleccionar"),
    WorkflowCreate(procedure="eliminar:acceso", flags=["without_accesses"], priority=3, next_step="eliminar:acceso:no_accesses"),
    WorkflowCreate(procedure="eliminar:acceso", flags=["access_selected"], priority=1, next_step="eliminar:acceso:ejecutar", mandatory_tools=["eliminar_acceso_tool"]),
    WorkflowCreate(procedure="gestionar:pase_invitados", flags=[], priority=1, next_step="gestionar:pase_invitados:ejecutar"),
    WorkflowCreate(procedure="actualizar:acceso", flags=["without_accesses"], priority=3, next_step="actualizar:acceso:no_accesses"),
    WorkflowCreate(procedure="actualizar:acceso", flags=["with_accesses", "without_access_selected"], priority=2, next_step="actualizar:acceso:seleccionar"),
    WorkflowCreate(procedure="actualizar:acceso", flags=["access_selected"], priority=1, next_step="actualizar:acceso:ejecutar", mandatory_tools=["actualizar_acceso_tool"]),
    WorkflowCreate(procedure="crear:solicitud_ayuda",flags = ["without_user_contact"], priority=1, next_step="crear:solicitud_ayuda:contacto"),
    WorkflowCreate(procedure="crear:solicitud_ayuda", flags=["with_user_contact"], priority=0, next_step="crear:solicitud_ayuda:crear"),

]

def seed_workflow() -> None:
    for row in WORKFLOW_SEED:
        crud_workflow.upsert(row)
