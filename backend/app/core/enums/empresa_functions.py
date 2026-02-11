# app/core/enums/empresa_functions.py

from enum import Enum
from typing import Dict, List, Iterable
from uuid import UUID

from sqlalchemy.orm import Session


class EmpresaFunctionalityEnum(str, Enum):
    """
    Funcionalidades de producto visibles a nivel de empresa.
    OJO: los valores deben coincidir con llm_function.code.
    """
    ORDENES = "ordenes"   # base (normalmente todas las empresas)
    ACCESOS = "accesos"
    CUOTAS = "cuotas"
    AUTOREGISTRO = "autoregistro"


class MenuEntryEnum(str, Enum):
    """
    Códigos abstractos de entradas de menú.
    El front luego los mapea a rutas/componentes concretos.
    """
    ORDENES_MAIN = "menu.ordenes.main"
    ORDENES_NEW = "menu.ordenes.new"

    ACCESOS_MAIN = "menu.accesos.main"

    CUOTAS_MAIN = "menu.cuotas.main"


class ToolKeyEnum(str, Enum):
    """
    Códigos de tools tal y como las ve el grafo (StructuredTool.name).
    IMPORTANT: Deben coincidir EXACTAMENTE con el name de la tool.
    """
    ACCESOS_CREAR = "crear_acceso_tool"
    ACCESOS_MODIFICAR = "modificar_acceso_tool"
    ACCESOS_ELIMINAR = "eliminar_acceso_tool"
    ORDENES_CREAR   = "crear_orden_tool"
    DIRECCION_CREAR = "crear_direccion_tool"
    CUENTA_CREAR = "crear_cuenta_tool"
    CUOTAS_CONSULTAR = "listar_cuotas_tool"


# ============================================================
#  FUNCIONALIDAD -> MENÚ
# ============================================================

FUNCIONALIDAD_MENU: Dict[EmpresaFunctionalityEnum, List[MenuEntryEnum]] = {
    EmpresaFunctionalityEnum.ORDENES: [
        MenuEntryEnum.ORDENES_MAIN,
        MenuEntryEnum.ORDENES_NEW,
    ],
    EmpresaFunctionalityEnum.ACCESOS: [
        MenuEntryEnum.ACCESOS_MAIN,
    ],
    EmpresaFunctionalityEnum.CUOTAS: [
        MenuEntryEnum.CUOTAS_MAIN,
    ],
    EmpresaFunctionalityEnum.AUTOREGISTRO: [],
}


# ============================================================
#  FUNCIONALIDAD -> TOOLS
# ============================================================

FUNCIONALIDAD_TOOLS: Dict[EmpresaFunctionalityEnum, List[ToolKeyEnum]] = {
    # ÓRDENES: de momento no ligamos tools aquí (son base),
    # pero el día que quieras condicionar tools de órdenes, las pones.
    EmpresaFunctionalityEnum.ORDENES: [
        # ToolKeyEnum.ORDENES_CREAR,
    ],
    EmpresaFunctionalityEnum.ACCESOS: [
        ToolKeyEnum.ACCESOS_CREAR,
        ToolKeyEnum.ACCESOS_MODIFICAR,
        ToolKeyEnum.ACCESOS_ELIMINAR,
    ],
    EmpresaFunctionalityEnum.CUOTAS: [
        ToolKeyEnum.CUOTAS_CONSULTAR,
    ],
    EmpresaFunctionalityEnum.AUTOREGISTRO: [
        ToolKeyEnum.DIRECCION_CREAR,
        ToolKeyEnum.CUENTA_CREAR,
    ],
}


# ============================================================
#  MAPA INVERSO: TOOL -> FUNCIONALIDADES
# ============================================================

TOOL_TO_FUNCIONALIDADES: Dict[str, List[EmpresaFunctionalityEnum]] = {}

for func, tools in FUNCIONALIDAD_TOOLS.items():
    for tool in tools:
        TOOL_TO_FUNCIONALIDADES.setdefault(tool.value, []).append(func)


# ============================================================
#  MAPA code_llm_function -> funcionalidad
# ============================================================

FUNCTION_CODE_TO_FUNC: Dict[str, EmpresaFunctionalityEnum] = {
    # Usamos los .value de los enums para mapear códigos de BBDD.
    EmpresaFunctionalityEnum.ORDENES.value: EmpresaFunctionalityEnum.ORDENES,
    EmpresaFunctionalityEnum.ACCESOS.value: EmpresaFunctionalityEnum.ACCESOS,
    EmpresaFunctionalityEnum.CUOTAS.value: EmpresaFunctionalityEnum.CUOTAS,
    EmpresaFunctionalityEnum.AUTOREGISTRO.value: EmpresaFunctionalityEnum.AUTOREGISTRO,
}


# ============================================================
#  HELPERS PARA MENÚ (ya los estabas usando)
# ============================================================

def compute_menu_entries_from_codes(function_codes: Iterable[str]) -> List[str]:
    """
    A partir de una lista de códigos de función (llm_function.code),
    devuelve la lista de IDs de entradas de menú (MenuEntryEnum.value)
    asociadas a esas funcionalidades (sin duplicados, manteniendo orden).
    """
    funcionalidades: List[EmpresaFunctionalityEnum] = []
    for code in function_codes:
        func = FUNCTION_CODE_TO_FUNC.get(code)
        if func and func not in funcionalidades:
            funcionalidades.append(func)

    menu_entries: List[MenuEntryEnum] = []
    for func in funcionalidades:
        menu_entries.extend(FUNCIONALIDAD_MENU.get(func, []))

    # Devolvemos los .value y deduplicamos preservando orden
    return list(dict.fromkeys(entry.value for entry in menu_entries))


def get_menu_entries_for_empresa(db: Session, empresa_id: UUID) -> List[str]:
    """
    Helper de alto nivel: obtiene function_codes desde SettingsFromDB
    y los traduce a menú.
    """
    from app.core.settings_from_db import SettingsFromDB

    function_codes = SettingsFromDB.get_empresa_function_codes(db, empresa_id)
    return compute_menu_entries_from_codes(function_codes)


__all__ = [
    "EmpresaFunctionalityEnum",
    "MenuEntryEnum",
    "ToolKeyEnum",
    "FUNCIONALIDAD_MENU",
    "FUNCIONALIDAD_TOOLS",
    "TOOL_TO_FUNCIONALIDADES",
    "FUNCTION_CODE_TO_FUNC",
    "compute_menu_entries_from_codes",
    "get_menu_entries_for_empresa",
]
