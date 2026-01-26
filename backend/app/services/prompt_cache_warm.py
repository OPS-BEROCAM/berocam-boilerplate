from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums.prompt_patterns import AgenteEnum, PatronEnum
from app.core.settings_from_db import SettingsFromDB
from app.graph.utils.prompt_vars import _get_db_blocks_cached
from app.models import PromptBlock
from app.models.empresa import Empresa
from app.models.servicio import Servicio
from app.services.cache_service import CacheCentral
from app.services.servicio_catalog_readable import (
    build_llm_catalog_pricing_params2,
    catalogo_pricing_cache_key,
)
from app.pricing_ast_v2.crear_cotizacion_tool import get_service_ctx
from app.utils.logger import logger


def _log_prompts(msg: str, *args) -> None:
    logger.info(msg, *args, extra={"topic": "prompt_cache_warm_prompts"})


def _log_other(msg: str, *args) -> None:
    logger.info(msg, *args, extra={"topic": "prompt_cache_warm_other"})


def warm_prompt_blocks_cache(*, db: Session, ttl_seconds: int = 86400) -> int:
    """
    Precarga en cache los prompt blocks activos para combinaciones existentes.
    Calienta base (Nestor) y overrides por empresa por separado.
    """
    def _warm_for_empresa(empresa_id, rows) -> int:
        warmed_local = 0
        for locale, pattern, agent, procedimiento in rows:
            try:
                patron_enum = PatronEnum(pattern)
                agente_enum = AgenteEnum(agent) if agent is not None else None
            except Exception:
                logger.warning(
                    "[prompt_cache_warm] Omitiendo cache warm por pattern/agent invalidos: %s/%s",
                    pattern,
                    agent,
                )
                continue
            if agente_enum is None:
                continue
            _get_db_blocks_cached(
                db,
                empresa_id=str(empresa_id) if empresa_id else None,
                locale=locale,
                patron=patron_enum,
                agente=agente_enum,
                procedimiento=procedimiento or "base",
                ttl_seconds=ttl_seconds,
            )
            warmed_local += 1
        return warmed_local

    warmed = 0
    nestor_id = SettingsFromDB.get_nestor_empresa_id(db)
    if nestor_id:
        base_rows = db.execute(
            select(
                PromptBlock.locale,
                PromptBlock.pattern,
                PromptBlock.agent,
                PromptBlock.procedimiento,
            )
            .where(PromptBlock.is_active == True)
            .where(PromptBlock.empresa_id == nestor_id)
            .distinct()
        ).all()
        warmed += _warm_for_empresa(nestor_id, base_rows)

    company_stmt = (
        select(
            PromptBlock.empresa_id,
            PromptBlock.locale,
            PromptBlock.pattern,
            PromptBlock.agent,
            PromptBlock.procedimiento,
        )
        .where(PromptBlock.is_active == True)
        .where(PromptBlock.empresa_id.isnot(None))
    )
    if nestor_id:
        company_stmt = company_stmt.where(PromptBlock.empresa_id != nestor_id)
    company_rows = db.execute(company_stmt.distinct()).all()
    for empresa_id, locale, pattern, agent, procedimiento in company_rows:
        warmed += _warm_for_empresa(empresa_id, [(locale, pattern, agent, procedimiento)])

    _log_prompts("[prompt_cache_warm] Cache warm completado: %s combinaciones", warmed)
    return warmed


def warm_service_catalog_cache(*, db: Session, ttl_seconds: int = 86400) -> int:
    """
    Precarga en cache el catalogo de servicios usado por el LLM.
    """
    empresa_ids = set()
    nestor_id = SettingsFromDB.get_nestor_empresa_id(db)
    if nestor_id:
        empresa_ids.add(nestor_id)

    svc_empresa_ids = db.execute(select(Servicio.empresa_id).distinct()).scalars().all()
    for eid in svc_empresa_ids:
        if eid:
            empresa_ids.add(eid)

    warmed = 0
    for empresa_id in empresa_ids:
        cache_key = catalogo_pricing_cache_key(empresa_id)
        CacheCentral.get_or_set(
            db=db,
            key=cache_key,
            compute_fn=lambda uid=empresa_id: build_llm_catalog_pricing_params2(db, uid),
            ttl=ttl_seconds,
            model=None,
        )
        warmed += 1
    _log_other("[prompt_cache_warm] Cache warm catalogo servicios: %s empresas", warmed)
    return warmed


def warm_pricing_service_ctx_cache(*, db: Session, ttl_seconds: int = 31_536_000) -> int:
    """
    Precarga en cache los contextos de pricing por servicio (pricing_ast_v2:svc_ctx).
    """
    rows = db.execute(
        select(Servicio.id, Servicio.empresa_id)
        .where(Servicio.activo == True)
        .where(Servicio.pricing_params.isnot(None))
    ).all()
    warmed = 0
    for servicio_id, empresa_id in rows:
        if not servicio_id or not empresa_id:
            continue
        try:
            get_service_ctx(
                servicio_id=str(servicio_id),
                empresa_id=str(empresa_id),
                db=db,
                local_cache=None,
                ttl=ttl_seconds,
            )
            warmed += 1
        except Exception as exc:
            logger.warning(
                "[prompt_cache_warm] No se pudo precargar svc_ctx servicio=%s: %s",
                servicio_id,
                exc,
            )
    _log_other("[prompt_cache_warm] Cache warm svc_ctx: %s servicios", warmed)
    return warmed


def warm_settings_cache(*, db: Session) -> int:
    """
    Precarga caches de SettingsFromDB para empresas (sin auditoria de chat).
    """
    stmt = select(Empresa.id)
    col_activo = getattr(Empresa, "activo", None)
    if col_activo is not None:
        stmt = stmt.where(col_activo == True)
    empresa_ids = db.execute(stmt).scalars().all()
    warmed = 0
    for empresa_id in empresa_ids:
        if not empresa_id:
            continue
        try:
            SettingsFromDB.get_empresa_function_codes(db, empresa_id)
            SettingsFromDB.get_empresa_timezone(db, empresa_id)
            SettingsFromDB.get_empresa_email_config(db, empresa_id)
            warmed += 1
        except Exception as exc:
            logger.warning(
                "[prompt_cache_warm] No se pudo precargar settings empresa=%s: %s",
                empresa_id,
                exc,
            )
    try:
        SettingsFromDB.get_nestor_empresa_id(db)
    except Exception:
        logger.exception("[prompt_cache_warm] No se pudo precargar empresa Nestor")
    _log_other("[prompt_cache_warm] Cache warm settings: %s empresas", warmed)
    return warmed
