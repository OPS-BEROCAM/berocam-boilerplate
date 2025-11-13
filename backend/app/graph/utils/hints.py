# app/graph/utils/hints.py

from typing import Optional
from  app.graph.flags import VALID_FLAGS as f

# Hints específicas por (intent_object, flag)
HINT_BY_INTENT_AND_FLAG: dict[tuple[str, str], str] = {
    # EJEMPLOS: rellena / ajusta a tu gusto
    ("crear:orden", f.USR_HAS_DATA_CONTACT): (
        "Antes de crear una orden, asegúrate en llm_ctx,views.user que los datos de contacto del usuario"
        "están completos (nombre, apellidos y correo electrónico). "
        "Si faltan, pídelo de forma clara y amable."
    ),
    ("crear:orden", f.ADDR_HAS_SELECTED): (
        "Para avanzar hacia la creación de la orden, necesitas una dirección de servicio seleccionada. "
        "Puedes conseguir que este flag se active ofreciendo las disponibles en llm_ctx.views.address al usuario para que seleccione o creando una nueva dirección."
    ),
    ("crear:orden", f.CLIENT_SELECTED): (
        "Antes de crear la orden, se debe seleccionar unaa cuenta de facturación"
        "Puedes consegui que este flag se active ofreciendo las disponibles en llm_ctx.views.address.client al usuario para que seleccione o creando una nueva cuenta."
    ),

    # Añade aquí más combinaciones intent_object + flag según tu diseño
}


# Hints genéricas por flag (fallback)
HINT_BY_FLAG: dict[str, str] = {
    "USR_HAS_DATA_CONTACT": (
        "Completa primero los datos de contacto del usuario (nombre, apellidos, correo electrónico) "
        "antes de continuar con operaciones de contratación o facturación."
    ),
    "ADDR_HAS_ANY": (
        "Es necesario disponer de al menos una dirección de servicio registrada. "
        "Ofrece al usuario ver las direcciones existentes o registrar una nueva."
    ),
    "ADDR_HAS_SELECTED": (
        "Debes asegurarte de que hay una dirección de servicio seleccionada para la operación en curso. "
        "Permite al usuario escoger entre las direcciones registradas."
    ),
    "PRINCIPAL_VALIDATED": (
        "La cuenta de facturación principal debe estar correctamente cumplimentada y validada "
        "antes de continuar con operaciones de contratación."
    ),
    "ORDER_READY_FOR_QUOTE": (
        "Asegúrate de tener definidos servicios, cantidades y parámetros necesarios "
        "para poder calcular un coste completo y explicárselo al usuario."
    ),
    # etc...
}


def build_hint_for_intent_and_flag(intent_object: str, flag: str) -> Optional[str]:
    """
    Construye la hint textual a partir de la pareja (intent_object, flag).
    Prioriza hints específicas por intent+flag y, si no las hay, usa una genérica por flag.
    """
    key = (intent_object or "").strip(), (flag or "").strip()
    if key in HINT_BY_INTENT_AND_FLAG:
        return HINT_BY_INTENT_AND_FLAG[key]

    return HINT_BY_FLAG.get(key[1])

# app/graph/utils/strip_get_hint.py, por ejemplo


