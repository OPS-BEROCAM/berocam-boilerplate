# app/graph/utils/prompt_vars.py
from __future__ import annotations
from typing import Optional, Dict, Literal
from sqlalchemy.orm import Session

from app.schemas import PromptLookupRequest
from app.services.prompt_lookup import build_lookup
from app.services.cache_service import CacheCentral
from app.graph.utils.llm_policy import (
    SYSTEM_CORE_BASE, STYLE_BASE, TACTICAL_BASE, TACTICAL_BASE_POST_TOOL
)
from app.utils.logger import logger

Phase = Literal["normal", "post_tools"]

def _concat(a: Optional[str], b: Optional[str]) -> str:
    a = (a or "").strip(); b = (b or "").strip()
    if a and b: return f"{a}\n\n{b}"
    return b or a or ""

def _wrap(tag: str, content: Optional[str]) -> str:
    c = (content or "").strip()
    return f"[{tag}]\n{c}" if c else ""

def _cache_key(empresa_id: Optional[str], locale: Optional[str]) -> str:
    # Si no usas locales, pásalo como None y la clave será única por empresa
    return f"prompt_blocks:{empresa_id or 'base'}:{locale or 'none'}"

def _get_db_blocks_cached(
    db: Session,
     *,
    empresa_id: Optional[str],
    locale: Optional[str],
    ttl_seconds: int,
    include_service_catalog: bool = False,
) -> Dict[str, str]:
    key = _cache_key(empresa_id, locale)

    def _compute():
        req = PromptLookupRequest(
            empresa_id=empresa_id,
            locale=locale,
            include_service_catalog=include_service_catalog,
        )
        pkg = build_lookup(db=db, req=req) or {}
        blocks = pkg.get("blocks", {}) or {}
        return {k: (v or "") for k, v in blocks.items()}

    return CacheCentral.get_or_set(db, key, _compute, ttl=ttl_seconds, model=None) or {}

def build_prompt_vars_phase_cached(
    *,
    phase: Phase,                        # "normal" | "post_tools"
    db: Session,
    empresa_id: Optional[str],
    locale: Optional[str],

    # ENTRADAS explícitas NO cacheadas aquí:
    tools_catalog_text: Optional[str] = None,        # catálogo de tools
    business_catalog_text: Optional[str] = None,     # catálogo de negocio
    llm_ctx_text: Optional[str] = None,              # bloque LLM_CTX ya serializado (p.ej. JSON)
    summary_text: Optional[str] = None,              # resumen si lo tienes

    # control
    cache_ttl_seconds: int = 120,
    add_service_catalog_from_db: bool = False,  # sumar service_catalog de BD al knowledge
    wrap_tags: bool = True,     
    confirmacion: Optional[str]= None                # envolver KNOWLEDGE/TOOLS/LLM_CTX con [TAG]
) -> Dict[str, str]:
    """
    Devuelve los slots de tu ChatPromptTemplate.
    • Lee SOLO bloques de BD (cacheados por empresa_id/locale).
    • Concatena system/style/tactical como BASE → BD → addon.
    • phase='post_tools' devuelve solo system_core/style/tactical_post_tool; resto "".
    • tools_catalog_text, business_catalog_text, llm_ctx_text y summary_text son entradas directas.
    """
    db_blocks = _get_db_blocks_cached(
        db, empresa_id=str(empresa_id) if empresa_id else None,
        locale=locale,
        ttl_seconds=cache_ttl_seconds,
        include_service_catalog=add_service_catalog_from_db,
    )

    # system/style/tactical
    system_core = _concat(SYSTEM_CORE_BASE, db_blocks.get("system_core"))
    
    style_block = _concat(STYLE_BASE, db_blocks.get("style"))
    tactical_base = TACTICAL_BASE_POST_TOOL if phase == "post_tools" else TACTICAL_BASE
    tactical_block = _concat(tactical_base, db_blocks.get("tactical"))
    #logger.info("TACTICAL:%s",tactical_block)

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
        return {
            "system_core": system_core or "",
            "tools_catalog_block": tools_catalog_block or "",
            "knowledge_block": "",
            "llm_ctx_block": llm_ctx_block or "",
            "style_block": style_block or "",
            "summary_block": "",
            "tactical_block": tactical_block or "",
        }

    return {
        "system_core": system_core or "",
        "tools_catalog_block": tools_catalog_block or "",
        "knowledge_block": knowledge_block or "",
        "llm_ctx_block": llm_ctx_block or "",
        "style_block": style_block or "",
        "summary_block": summary_block,
        "tactical_block": tactical_block or "",
    }
