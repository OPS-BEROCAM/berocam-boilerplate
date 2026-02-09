# app/core/enums/prompt_patterns.py

from enum import Enum


# ============================================================
#  ENUMS DE PATRONES, AGENTES Y BLOQUES
# ============================================================

class PatronEnum(str, Enum):
    """
    Tipologías completas de arquitectura conversacional.
    """
    BASIC_DUAL_AGENT = "principal_axuiliar"                      # Decisor+Interlocutor + Aux Ejecución
    DUAL_ORCHESTRATOR_INTERPRETER = "orquestador_interlocutor"   # Orquestador + Intérprete/UX
    TRIPLE_SPLIT_ROLES = "roles_separados"                       # Orquestador + Ejecutor + Resolutor QA


class AgenteEnum(str, Enum):
    """
    Tipos de agentes que pueden componer un patrón.
    """
    ORQUESTADOR_INTERLOCUTOR = "orquestador_interlocutor"
    AUX_EJECUCION = "aux_ejecucion"
    ORQUESTADOR = "orquestador"
    INTERLOCUTOR = "interlocutor"
    CLASIFICADOR = "clasificador"
    

class BloqueEnum(str, Enum):
    """
    Tipos de bloques disponibles en la construcción final del prompt.
    """
    SYSTEM_CORE = "system_core"
    STYLE = "style"
    TACTICAL = "tactical"
    RENDER = "rendering"


# ============================================================
#  RELACIONES PATRÓN -> AGENTES
# ============================================================

PATRON_AGENTES = {
    PatronEnum.BASIC_DUAL_AGENT: [
        AgenteEnum.ORQUESTADOR_INTERLOCUTOR,
        AgenteEnum.AUX_EJECUCION,
        AgenteEnum.CLASIFICADOR,
    ],

    PatronEnum.DUAL_ORCHESTRATOR_INTERPRETER: [
        AgenteEnum.ORQUESTADOR,
        AgenteEnum.INTERLOCUTOR,
    ],

    PatronEnum.TRIPLE_SPLIT_ROLES: [
        AgenteEnum.ORQUESTADOR,
        AgenteEnum.INTERLOCUTOR,
        AgenteEnum.AUX_EJECUCION,
        
    ],
}


# ============================================================
#  RELACIONES AGENTE -> BLOQUES
#
#  Describe qué bloques usa cada agente según sus funciones:
#    - SYSTEM_CORE: reglas globales, seguridad, contexto base
#    - STYLE: tono, formato, UX, comunicación con usuario
#    - TACTICAL: reglas de orquestación, uso de tools, gating
# ============================================================

AGENTE_BLOQUES = {
    # Patrón 1
    AgenteEnum.ORQUESTADOR_INTERLOCUTOR: [
        BloqueEnum.SYSTEM_CORE,
        BloqueEnum.TACTICAL,
        BloqueEnum.STYLE,
        BloqueEnum.RENDER,
    ],
    AgenteEnum.AUX_EJECUCION: [
        BloqueEnum.SYSTEM_CORE,
        BloqueEnum.TACTICAL,
        BloqueEnum.STYLE,
        BloqueEnum.RENDER,
    ],
    AgenteEnum.CLASIFICADOR: [
        BloqueEnum.SYSTEM_CORE,
        BloqueEnum.TACTICAL,
        BloqueEnum.STYLE,
        BloqueEnum.RENDER,
    ],

    # Patrón 2
    AgenteEnum.ORQUESTADOR: [
        BloqueEnum.SYSTEM_CORE,
        BloqueEnum.TACTICAL,
        BloqueEnum.RENDER,
    ],
    AgenteEnum.INTERLOCUTOR: [
        BloqueEnum.SYSTEM_CORE,
        BloqueEnum.TACTICAL,
        BloqueEnum.STYLE,
        BloqueEnum.RENDER,
    ],

}

# Qué slots de prompt usa cada agente
# (nombres de las claves que devolverá build_prompt_vars_cached)
AGENTE_SLOTS = {
    AgenteEnum.ORQUESTADOR_INTERLOCUTOR: [
        "system_core",
        "style_block",
        "tactical_block",
        "tools_catalog_block",
        "knowledge_block",
        "llm_ctx_block",
        "summary_block",
        "runtime_guardrail_block",
        "render_block",
        "reinforce_block",
    ],
    AgenteEnum.AUX_EJECUCION: [
        "system_core",
        "tactical_block",
        "style_block",
        "tools_catalog_block",
        "llm_ctx_block",
        "summary_block",
        "runtime_guardrail_block",
        "render_block",
        "reinforce_block",
    ],
    AgenteEnum.CLASIFICADOR: [
        "system_core",
        "tactical_block",
        "style_block",
        "tools_catalog_block",
        "llm_ctx_block",
        "summary_block",
        "runtime_guardrail_block",
        "render_block",
        "reinforce_block",
    ],
    AgenteEnum.ORQUESTADOR: [
        "system_core",
        "tactical_block",
        "tools_catalog_block",
        "llm_ctx_block",
        "summary_block",
        "runtime_guardrail_block",
        "render_block",
        "reinforce_block",
    ],
    AgenteEnum.INTERLOCUTOR: [
        "system_core",
        "style_block",
        "knowledge_block",
        "llm_ctx_block",
        "summary_block",
        "runtime_guardrail_block",
        "render_block",
        "reinforce_block",
    ],

}

# ============================================================
# Export general (opcional)
# ============================================================

__all__ = [
    "AGENTE_SLOTS",
    "PatronEnum",
    "AgenteEnum",
    "BloqueEnum",
    "PATRON_AGENTES",
    "AGENTE_BLOQUES",
]
