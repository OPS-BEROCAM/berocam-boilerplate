# app/graph/utils/prompt_vars.py
from __future__ import annotations

from typing import Optional, Dict, Literal
from sqlalchemy.orm import Session

from app.schemas import PromptLookupRequest
from app.graph.make_tools import get_intent_object_canon
from app.core.settings_from_db import SettingsFromDB
from app.services.prompt_lookup import build_lookup
from app.services.cache_service import CacheCentral
 

from app.utils.logger import logger
from app.core.enums.prompt_patterns import (
    PatronEnum,
    AgenteEnum,
    BloqueEnum,
    PATRON_AGENTES,
    AGENTE_BLOQUES,
    AGENTE_SLOTS
)





Phase = Literal["normal", "post_tools"]


def _concat(a: Optional[str], b: Optional[str]) -> str:
    a = (a or "").strip()
    b = (b or "").strip()
    if a and b:
        return f"{a}\n\n{b}"
    return b or a or ""


def _wrap(tag: str, content: Optional[str]) -> str:
    c = (content or "").strip()
    return f"[{tag}]\n{c}" if c else ""


def _cache_key(
    empresa_id: Optional[str],
    locale: Optional[str],
    patron: PatronEnum,
    agente: AgenteEnum,
) -> str:
    """
    Clave de caché estable por empresa, locale, patrón y agente.

    - empresa_id: None => 'base'
    - locale: None => 'none'
    - patron: PatronEnum (p.ej. BASIC_DUAL_AGENT)
    - agente: AgenteEnum (p.ej. ORQUESTADOR)
    """
    return (
        f"prompt_blocks:"
        f"{empresa_id or 'base'}:"
        f"{locale or 'none'}:"
        f"{patron.value}:"
        f"{agente.value}"
    )


def _get_db_blocks_cached(
    db: Session,
    *,
    empresa_id: Optional[str],
    locale: Optional[str],
    patron: PatronEnum,
    agente: AgenteEnum,
    ttl_seconds: int,
    include_service_catalog: bool = False,
) -> Dict[str, str]:
    """
    Devuelve los bloques de prompt configurados en BBDD para:
    (empresa_id, locale, patron, agente).

    build_lookup se encarga de hacer el merge:
    - patrón base (Nestor)
    - overrides por empresa
    - agente concreto
    y devolver un paquete con blocks: { "system_core": "...", "style": "...", ... }
    """
    key = _cache_key(empresa_id, locale, patron, agente)

    def _compute():
        req = PromptLookupRequest(
            empresa_id=empresa_id,
            locale=locale,
            pattern=patron.value,    # patrón textual
            agent=agente.value,      # agente textual
            include_service_catalog=include_service_catalog,
        )
        pkg = build_lookup(db=db, req=req) or {}
        blocks = pkg.get("blocks", {}) or {}
        # Normalizamos a str
        return {k: (v or "") for k, v in blocks.items()}

    return CacheCentral.get_or_set(db, key, _compute, ttl=ttl_seconds, model=None) or {}


def build_prompt_vars(
    *,
    #phase: Phase,  # "normal" | "post_tools"
    db: Session,
    empresa_id: Optional[str],
    locale: Optional[str],
    patron: PatronEnum,
    agente: AgenteEnum,
    # ENTRADAS explícitas NO cacheadas aquí:
    tools_catalog_text: Optional[str] = None,     # catálogo de tools (solo normal)
    business_catalog_text: Optional[str] = None,  # catálogo de negocio
    llm_ctx_text: Optional[str] = None,           # bloque LLM_CTX ya serializado (p.ej. JSON)
    summary_text: Optional[str] = None,           # resumen si lo tienes
    # control
    cache_ttl_seconds: int = 120,
    add_service_catalog_from_db: bool = False,    # sumar service_catalog de BD al knowledge
    wrap_tags: bool = True,
    confirmacion: Optional[str] = None,           # legado / compat
) -> Dict[str, str]:
    """
    Devuelve los slots de tu ChatPromptTemplate especificados para el agente y patrón seleccionados.


    Inputs estructurales:
    - patron: PatronEnum → define el patrón de agentes (arquitectura conversacional).
    - agente: AgenteEnum → agente concreto dentro de ese patrón.

    Lógica:
    - Verifica que el agente pertenece al patrón (PATRON_AGENTES).
    - Usa AGENTE_BLOQUES[agente] para saber qué bloques (SYSTEM_CORE, STYLE, TACTICAL)
      deben aplicarse.
    - Pide a build_lookup los prompt_blocks correctos para (empresa, locale, patron, agente).
    - Concatena:
      La version bse de Nestor con los  bloques de BBDD.
    - Devuelve las claves específicas del agente/patrón seleccionados.
      
    """

    # 0) Validación: agente debe pertenecer al patrón
    agentes_validos = PATRON_AGENTES.get(patron, [])
    if agente not in agentes_validos:
        raise ValueError(
            f"Agente {agente.value} no pertenece al patrón {patron.value}. "
            f"Agentes válidos: {[a.value for a in agentes_validos]}"
        )

    # 1) Qué bloques usa este agente según AGENTE_BLOQUES
    bloques_agente = set(AGENTE_BLOQUES.get(agente, []))  # set de BloqueEnum

    usa_system_core = BloqueEnum.SYSTEM_CORE in bloques_agente
    usa_style       = BloqueEnum.STYLE       in bloques_agente
    usa_tactical    = BloqueEnum.TACTICAL    in bloques_agente

    
    # 2) Obtener bloques desde BBDD (cacheados)
    db_blocks = _get_db_blocks_cached(
        db,
        empresa_id=str(empresa_id) if empresa_id else None,
        locale=locale,
        patron=patron,
        agente=agente,
        ttl_seconds=cache_ttl_seconds,
        include_service_catalog=add_service_catalog_from_db,
    )
  

 

    # 3) Construcción de bloques system/style/tactical (base + BBDD) según agente

    # SYSTEM_CORE
    if usa_system_core:
        system_core =  db_blocks.get("system_core")
    else:
        system_core = ""


    # STYLE
    if usa_style:
        style_block =  db_blocks.get("style")
    else:
        style_block = ""

    # TACTICAL
    if usa_tactical:
        tactical_block = db_blocks.get("tactical")

    # 🔹 INTENT_OBJECT_CANON dinámico SOLO si el agente usa táctica
    if usa_tactical:
        try:
            intent_object_canon = get_intent_object_canon(logger=logger)
            logger.info("Canon intent-object: %s.", intent_object_canon)
        except Exception:
            logger.exception(
                "Error obteniendo intent_object_canon; se omite el bloque dinámico."
            )
            intent_object_canon = []

        if intent_object_canon:
            canon_str = ", ".join(f'"{io}"' for io in intent_object_canon)
            extra_tactical = (
                "[INTENT_OBJECT_CANON]\n"
                f"INTENT_OBJECT_CANON = [{canon_str}]\n"
                "Sólo puedes usar combinaciones EXACTAS de INTENT:OBJECT presentes en esta lista.\n"
                "No inventes nuevos INTENT ni nuevos OBJECT.\n"
            )
            tactical_block = _concat(tactical_block, extra_tactical)

    # 4) catálogos (entradas) — independientes del agente/patrón
    tools_catalog_block = (tools_catalog_text or "").strip()
    knowledge_block     = (business_catalog_text or "").strip()

    if add_service_catalog_from_db:
        knowledge_block = _concat(knowledge_block, db_blocks.get("service_catalog"))

    # 5) llm_ctx + summary (entradas)
    llm_ctx_block = (llm_ctx_text or "").strip()
    summary_block = (summary_text or "").strip()

    # 6) Wrapping opcional
    if wrap_tags:
        if tools_catalog_block:
            tools_catalog_block = _wrap("TOOLS_CATALOG", tools_catalog_block)
        if knowledge_block:
            knowledge_block = _wrap("KNOWLEDGE", knowledge_block)
        if llm_ctx_block:
            llm_ctx_block = _wrap("LLM_CTX", llm_ctx_block)

    
    full_vars = {
        "system_core":        system_core,
        "style_block":        style_block,
        "tactical_block":     tactical_block,
        "tools_catalog_block": tools_catalog_block,
        "knowledge_block":     knowledge_block,
        "llm_ctx_block":       llm_ctx_block,
        "summary_block":       summary_block,
    }

    slots_finales = AGENTE_SLOTS.get(agente, [])
   

    vars_finales = {k: full_vars[k] for k in slots_finales if k in full_vars}
    return vars_finales
    
