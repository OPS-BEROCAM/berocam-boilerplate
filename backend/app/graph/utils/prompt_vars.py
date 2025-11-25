# app/graph/utils/prompt_vars.py
from __future__ import annotations
from typing import Optional, Dict, Literal
from sqlalchemy.orm import Session

from app.schemas import PromptLookupRequest
from app.graph.make_tools import get_intent_object_canon

from app.services.prompt_lookup import build_lookup
from app.services.cache_service import CacheCentral
from app.graph.utils.llm_policy import (
    SYSTEM_CORE_BASE,
    SYSTEM_CORE_PT,
    STYLE_BASE,
    TACTICAL_BASE,
    TACTICAL_BASE_POST_TOOL,
)
from app.utils.logger import logger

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


def _cache_key(empresa_id: Optional[str], locale: Optional[str], pattern: str) -> str:
    """Clave de caché estable por empresa, locale y pattern/langraph."""
    return f"prompt_blocks:{empresa_id or 'base'}:{locale or 'none'}:{pattern or 'default'}"


def _get_db_blocks_cached(
    db: Session,
    *,
    empresa_id: Optional[str],
    locale: Optional[str],
    pattern: str,
    ttl_seconds: int,
    include_service_catalog: bool = False,
) -> Dict[str, str]:
    key = _cache_key(empresa_id, locale, pattern)

    def _compute():
        req = PromptLookupRequest(
            empresa_id=empresa_id,
            locale=locale,
            pattern=pattern,
            include_service_catalog=include_service_catalog,
        )
        pkg = build_lookup(db=db, req=req) or {}
        blocks = pkg.get("blocks", {}) or {}
        return {k: (v or "") for k, v in blocks.items()}

    return CacheCentral.get_or_set(db, key, _compute, ttl=ttl_seconds, model=None) or {}


def build_prompt_vars_phase_cached(
    *,
    phase: Phase,  # "normal" | "post_tools"
    db: Session,
    empresa_id: Optional[str],
    locale: Optional[str],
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
    pattern: str = "default",                     # langraph/patrón que define agentes
) -> Dict[str, str]:
    """
    Devuelve los slots de tu ChatPromptTemplate para 'normal' y 'post_tools'.

    - Siempre retorna las MISMAS claves para compatibilidad:
      system_core, knowledge_block, llm_ctx_block, style_block,
      tactical_block, tactical_block_post, tools_catalog_block, summary_block.
    - En 'post_tools' deja vacíos los que no aplican (p.ej., tools_catalog_block).
    - Concatena BASE → BD.
    - Puede envolver KNOWLEDGE / TOOLS / LLM_CTX con tags si wrap_tags=True.
    """
    db_blocks = _get_db_blocks_cached(
        db,
        empresa_id=str(empresa_id) if empresa_id else None,
        locale=locale,
        pattern=pattern,
        ttl_seconds=cache_ttl_seconds,
        include_service_catalog=add_service_catalog_from_db,
    )

    # system / style / tactical
    system_core_normal = _concat(SYSTEM_CORE_BASE, db_blocks.get("system_core"))
    system_core_post = _concat(SYSTEM_CORE_PT, db_blocks.get("system_core_pt"))
    style_block = _concat(STYLE_BASE, db_blocks.get("style"))
    tactical_block_normal = _concat(TACTICAL_BASE, db_blocks.get("tactical"))
    tactical_block_post = _concat(TACTICAL_BASE_POST_TOOL, db_blocks.get("tactical_pt"))


    # 🔹 NUEVO: inyectar INTENT_OBJECT_CANON dinámico en el tactical
    try:
        intent_object_canon = get_intent_object_canon(logger=logger)
        logger.info("Canon intent-object: %s.",intent_object_canon)

    except Exception:
        logger.exception("Error obteniendo intent_object_canon; se omite el bloque dinámico.")
        intent_object_canon = []

    if intent_object_canon:
        # Formato barato en tokens y fácil de parsear para el LLM
        canon_str = ", ".join(f'"{io}"' for io in intent_object_canon)
        extra_tactical = (
            "[INTENT_OBJECT_CANON]\n"
            f"INTENT_OBJECT_CANON = [{canon_str}]\n"
            "Sólo puedes usar combinaciones EXACTAS de INTENT:OBJECT presentes en esta lista.\n"
            "No inventes nuevos INTENT ni nuevos OBJECT.\n"
        )
        tactical_block_normal = _concat(tactical_block_normal, extra_tactical)

    # catálogos (entradas)
    tools_catalog_block = (tools_catalog_text or "").strip()
    knowledge_block = (business_catalog_text or "").strip()
    if add_service_catalog_from_db:
        knowledge_block = _concat(knowledge_block, db_blocks.get("service_catalog"))

    # llm_ctx + summary (entradas)
    llm_ctx_block = (llm_ctx_text or "").strip()
    summary_block = (summary_text or "").strip()

    if wrap_tags:
        if tools_catalog_block:
            tools_catalog_block = _wrap("TOOLS_CATALOG", tools_catalog_block)
        if knowledge_block:
            knowledge_block = _wrap("KNOWLEDGE", knowledge_block)
        if llm_ctx_block:
            llm_ctx_block = _wrap("LLM_CTX", llm_ctx_block)



    if phase == "post_tools":
        # En post-tools NO exponemos catálogo de tools; knowledge opcionalmente vacío
        return {
            "system_core": system_core_post or "",
            "tools_catalog_block": "",  # ← explícitamente vacío en post-tools
            "knowledge_block": "",      # si quisieras, podrías mantener knowledge aquí
            "llm_ctx_block": llm_ctx_block or "",
            "style_block": style_block or "",
            "summary_block": "",        # sin resumen en post-tools por defecto
            "tactical_block": "",       # la plantilla post debería usar tactical_block_post
            "tactical_block_post": tactical_block_post or "",
        }

    # phase == "normal"
    return {
        "system_core": system_core_normal or "",
        "tools_catalog_block": tools_catalog_block or "",
        "knowledge_block": knowledge_block or "",
        "llm_ctx_block": llm_ctx_block or "",
        "style_block": style_block or "",
        "summary_block": summary_block,
        "tactical_block": tactical_block_normal or "",
        "tactical_block_post": tactical_block_post or "",  # disponible por compat si la plantilla lo usa
    }
