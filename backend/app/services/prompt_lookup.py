# app/services/prompt_lookup.py
from __future__ import annotations
from typing import Dict, Optional, List, Tuple, Any
from uuid import UUID
from app.core.settings_from_db import SettingsFromDB
import json

from sqlalchemy.orm import Session
from sqlalchemy import select, and_, or_

from app.models import PromptBlock  # ORM
from app.schemas import PromptLookupRequest, MergeMode
from app.core.enums.prompt_patterns import BloqueEnum

# ----- Utilidades de locale -----

def _locale_candidates(locale: Optional[str]) -> List[Optional[str]]:
    """
    Orden de fallback:
      1) locale exacto (p.ej., 'es-DO')
      2) primario (p.ej., 'es')
      3) None
    """
    if not locale:
        return [None]
    loc = locale.strip()
    candidates: List[Optional[str]] = [loc]
    if "-" in loc:
        primary = loc.split("-", 1)[0]
        if primary and primary != loc:
            candidates.append(primary)
    candidates.append(None)
    # Eliminar duplicados manteniendo orden
    seen = set()
    uniq: List[Optional[str]] = []
    for c in candidates:
        if c not in seen:
            uniq.append(c)
            seen.add(c)
    return uniq


# ----- Fetch de bloque activo con fallback de locale -----

def _get_active_block(
    db: Session,
    *,
    empresa_id: Optional[UUID],
    kind: str,
    locale: Optional[str],
    pattern: str,
    agent: Optional[str],
    procedimiento: Optional[str],
) -> Optional[PromptBlock]:
    """
    Devuelve el bloque ACTIVO que mejor encaja por (empresa_id, kind, locale),
    con prioridad de locale según _locale_candidates.
    """
    
    for cand_locale in _locale_candidates(locale):
        stmt = (
            select(PromptBlock)
            .where(
                and_(
                    # Igualdad segura con NULL para empresa_id y locale
                    (PromptBlock.empresa_id.is_(empresa_id) if empresa_id is None else PromptBlock.empresa_id == empresa_id),
                    PromptBlock.kind == kind,
                    PromptBlock.pattern == pattern,
                    PromptBlock.procedimiento == (procedimiento or "base"),
                    (PromptBlock.agent.is_(agent) if agent is None else PromptBlock.agent == agent),
                    (PromptBlock.locale.is_(cand_locale) if cand_locale is None else PromptBlock.locale == cand_locale),
                    PromptBlock.is_active == True,
                )
            )
            .order_by(PromptBlock.version.desc())  # prioriza versión más alta
            .limit(1)
        )
        obj = db.execute(stmt).scalars().first()
        if obj:
            return obj
    return None


def _get_active_blocks_for_kinds(
    db: Session,
    *,
    empresa_id: Optional[UUID],
    kinds: List[str],
    locale: Optional[str],
    pattern: str,
    agent: Optional[str],
    procedimiento: Optional[str],
) -> Dict[str, Optional[PromptBlock]]:
    """
    Devuelve un bloque activo por kind, respetando prioridad de locale y version.
    """
    if not kinds:
        return {}

    locales = _locale_candidates(locale)
    non_null_locales = [l for l in locales if l is not None]
    locale_filter = None
    if non_null_locales and None in locales:
        locale_filter = or_(PromptBlock.locale.in_(non_null_locales), PromptBlock.locale.is_(None))
    elif non_null_locales:
        locale_filter = PromptBlock.locale.in_(non_null_locales)
    else:
        locale_filter = PromptBlock.locale.is_(None)

    stmt = (
        select(PromptBlock)
        .where(
            and_(
                (PromptBlock.empresa_id.is_(empresa_id) if empresa_id is None else PromptBlock.empresa_id == empresa_id),
                PromptBlock.kind.in_(kinds),
                PromptBlock.pattern == pattern,
                PromptBlock.procedimiento == (procedimiento or "base"),
                (PromptBlock.agent.is_(agent) if agent is None else PromptBlock.agent == agent),
                locale_filter,
                PromptBlock.is_active == True,
            )
        )
        .order_by(PromptBlock.version.desc())
    )
    rows = list(db.execute(stmt).scalars().all())

    out: Dict[str, Optional[PromptBlock]] = {k: None for k in kinds}
    for kind in kinds:
        for loc in locales:
            candidates = [
                r for r in rows
                if r.kind == kind and (r.locale == loc or (loc is None and r.locale is None))
            ]
            if candidates:
                out[kind] = candidates[0]
                break
    return out


# ----- Merge helpers -----

def _merge_concat(base_text: Optional[str], company_text: Optional[str]) -> Optional[str]:
    """
    Concatena con un separador claro si hay ambos. Si solo hay uno, devuelve ese.
    """
    if base_text and company_text:
        # Separador visual suave
        return f"{base_text.rstrip()}\n\n{company_text.lstrip()}"
    return company_text or base_text

def _deep_merge_dict(a: Dict[str, Any], b: Dict[str, Any]) -> Dict[str, Any]:
    """
    Merge profundo simple: b sobre a. Si ambos valores son dict, fusiona recursivo.
    """
    out = dict(a)
    for k, v in b.items():
        if k in out and isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = _deep_merge_dict(out[k], v)
        else:
            out[k] = v
    return out

def _try_json_merge(base_text: Optional[str], company_text: Optional[str]) -> Optional[str]:
    """
    Si ambos son JSON válidos (dict/list), hace merge dict (empresa sobre base).
    - dict+dict → deep-merge
    - list/list → empresa sustituye base (regla simple)
    - tipos mezclados → empresa tiene prioridad
    Si falla el parseo, cae a concatenación de texto.
    """
    if base_text is None and company_text is None:
        return None
    try:
        base_val = json.loads(base_text) if base_text else None
        comp_val = json.loads(company_text) if company_text else None
    except Exception:
        return _merge_concat(base_text, company_text)

    if base_val is None:
        return json.dumps(comp_val, ensure_ascii=False, indent=2)
    if comp_val is None:
        return json.dumps(base_val, ensure_ascii=False, indent=2)

    if isinstance(base_val, dict) and isinstance(comp_val, dict):
        merged = _deep_merge_dict(base_val, comp_val)  # empresa sobre base
        return json.dumps(merged, ensure_ascii=False, indent=2)
    if isinstance(base_val, list) and isinstance(comp_val, list):
        # Regla: empresa sustituye
        return json.dumps(comp_val, ensure_ascii=False, indent=2)

    # Tipos diferentes → empresa manda
    return json.dumps(comp_val, ensure_ascii=False, indent=2)



def _resolve_kind(
    *,
    kind: str,
    base: Optional[PromptBlock],
    company: Optional[PromptBlock],
    merge_system: MergeMode,
    merge_style: MergeMode,
    merge_tactical: MergeMode,
) -> Optional[str]:
    """
    Devuelve el contenido final para un 'kind' aplicando la política de merge.
    """
    base_txt = base.content if base else None
    comp_txt = company.content if company else None

    if kind == BloqueEnum.STYLE.value:
        if merge_style == "concat":
            return _merge_concat(base_txt, comp_txt)
        return comp_txt or base_txt

    if kind == BloqueEnum.SYSTEM_CORE.value:
        if merge_system == "concat":
            return _merge_concat(base_txt, comp_txt)
        return comp_txt or base_txt
    
    if kind == BloqueEnum.TACTICAL.value:
        if merge_tactical == "concat":
            return _merge_concat(base_txt, comp_txt)
        return comp_txt or base_txt

    # Fallback genérico
    return comp_txt or base_txt


# ----- Servicio público -----

def build_lookup(
    *,
    db: Session,
    req: PromptLookupRequest,
) -> Dict[str, Any]:
    """
    Ensambla un paquete de bloques listo para inyectar en el LLM.
    Retorna:
      {
        "blocks": { kind: content_str },
        "sources": {
           kind: {
             "base": {"id": UUID, "version": int, "locale": str|None, "empresa_id": UUID|None}|None,
             "company": {...}|None
           }
        }
      }
    """
    empresa_id = req.empresa_id
    locale = req.locale
    pattern = (req.pattern or "default").strip() or "default"
    agent = req.agent
    procedimiento = (req.procedimiento or "base").strip() or "base"
    kind_filter = (req.kind or "").strip() or None
    merge_system = req.merge_system
    merge_style = req.merge_style
    merge_tactical = req.merge_tactical
    
    kinds: List[str] = (
        [kind_filter] if kind_filter else [k.value for k in BloqueEnum])


    blocks: Dict[str, Optional[str]] = {}
    sources: Dict[str, Dict[str, Optional[Dict[str, Any]]]] = {}


    nestor_id = SettingsFromDB.get_nestor_empresa_id(db)
    
    base_blocks = _get_active_blocks_for_kinds(
        db,
        empresa_id=nestor_id,
        kinds=kinds,
        locale=locale,
        pattern=pattern,
        agent=agent,
        procedimiento=procedimiento,
    )
    cmp_blocks = _get_active_blocks_for_kinds(
        db,
        empresa_id=empresa_id,
        kinds=kinds,
        locale=locale,
        pattern=pattern,
        agent=agent,
        procedimiento=procedimiento,
    )

    for kind in kinds:
        base_blk = base_blocks.get(kind)
        cmp_blk = cmp_blocks.get(kind)

        content = _resolve_kind(
            kind=kind,
            base=base_blk,
            company=cmp_blk,
            merge_system=merge_system,
            merge_style=merge_style,
            merge_tactical=merge_tactical,
        )

        blocks[kind] = content

        sources[kind] = {
            "base": (
                {
                    "id": str(base_blk.id),
                    "version": base_blk.version,
                    "locale": base_blk.locale,
                    "empresa_id": str(base_blk.empresa_id) if base_blk.empresa_id else None,
                    "pattern": base_blk.pattern,
                }
                if base_blk
                else None
            ),
            "company": (
                {
                    "id": str(cmp_blk.id),
                    "version": cmp_blk.version,
                    "locale": cmp_blk.locale,
                    "empresa_id": str(cmp_blk.empresa_id) if cmp_blk.empresa_id else None,
                    "pattern": cmp_blk.pattern,
                }
                if cmp_blk
                else None
            ),
        }

    # Filtra None para no ensuciar el paquete final
    blocks_clean = {k: v for k, v in blocks.items() if v is not None}
    
    return {
        "blocks": blocks_clean,
        "sources": sources,
    }
