# app/graph/utils/prompt_vars.py
from __future__ import annotations

from typing import Optional, Dict
from sqlalchemy.orm import Session

from app.schemas import PromptLookupRequest
from app.graph.make_tools import get_intent_object_canon
from app.core.config import settings
from app.core.settings_from_db import SettingsFromDB  # Si no lo usas, puedes eliminar este import
from app.services.prompt_lookup import build_lookup
from app.services.cache_service import CacheCentral

from app.utils.logger import logger
from app.core.enums.prompt_patterns import (
    PatronEnum,
    AgenteEnum,
    BloqueEnum,
    PATRON_AGENTES,
    AGENTE_BLOQUES,
    AGENTE_SLOTS,
)


def _concat(a: Optional[str], b: Optional[str]) -> str:
    """
    Concatena dos bloques de texto con un salto de línea intermedio
    sólo si ambos tienen contenido no vacío.
    """
    a = (a or "").strip()
    b = (b or "").strip()
    if a and b:
        return f"{a}\n{b}"
    return b or a or ""


def _wrap(tag: str, content: Optional[str]) -> str:
    """
    Envuelve un bloque de texto en una etiqueta [TAG] si tiene contenido.
    """
    c = (content or "").strip()
    if not c:
        return ""
    return f"[BLOQUE: {tag}]\n{c}\n[/BLOQUE: {tag}]"


def _prompt_extra(trace_id: Optional[str]) -> dict:
    # prompt_vars logs should go to main log, not the prompts-only file
    extra: dict = {}
    if trace_id:
        extra["trace_id"] = trace_id
    return extra


def _pmsg(msg: str, trace_id: Optional[str]) -> str:
    if trace_id:
        return f"[trace_id={trace_id}] {msg}"
    return msg


def _cache_key(
    empresa_id: Optional[str],
    locale: Optional[str],
    patron: PatronEnum,
    agente: AgenteEnum,
    procedimiento: Optional[str],
) -> str:
    """
    Devuelve la clave de caché única que identifica
    un conjunto de prompt_blocks ya resueltos por build_lookup.

    La identificación incluye:
    - empresa_id     → permite overrides específicos de empresa
    - locale         → versión localizada (o 'none' si no aplica)
    - patron         → patrón conversacional global
    - agente         → agente dentro del patrón
    - procedimiento  → segmento táctico específico (01/02/03)

    Nota:
      - 'base' significa "no aplica override" tanto para empresa como para procedimiento.
      - No se cachea cada bloque por separado: se cachea el paquete completo
        de blocks devuelto por build_lookup (system_core, style, tactical, etc.).
    """
    return (
        "prompt_blocks:"
        f"{empresa_id or 'base'}:"
        f"{locale or 'none'}:"
        f"{patron.value}:"
        f"{agente.value}:"
        f"{(procedimiento or 'base')}"
    )


def _get_db_blocks_cached(
    db: Session,
    *,
    empresa_id: Optional[str],
    locale: Optional[str],
    patron: PatronEnum,
    agente: AgenteEnum,
    procedimiento: str = "base",
    ttl_seconds: int,
    include_service_catalog: bool = False,
    trace_id: Optional[str] = None,
) -> Dict[str, str]:
    """
    Recupera desde caché (o computa si no existe) el paquete de prompt_blocks
    que aplica para:
        empresa_id + locale + patrón + agente + procedimiento.

    'build_lookup' ya se encarga internamente de:
        - cargar las definiciones base del patrón
        - aplicar overrides por empresa
        - cargar sólo los bloques correspondientes al agente
        - fusionar todo en un único paquete:
              {"blocks": {"system_core": "...", "style": "...", "tactical": "..."}}

    Esta función:
        - sólo cachea el dict blocks[kind] = texto
        - NO compone varios procedimientos: eso lo hace compose_block
        - devuelve siempre strings (vaciados si no existen)
    """
    key = _cache_key(empresa_id, locale, patron, agente, procedimiento)

    def _compute():
        logger.info(
            _pmsg("[prompt_vars] Cache miss: building prompt blocks for procedure=%s (ttl=%s, key=%s)", trace_id),
            procedimiento,
            ttl_seconds,
            key,
            extra=_prompt_extra(trace_id),
        )
        req = PromptLookupRequest(
            empresa_id=empresa_id,
            locale=locale,
            pattern=patron.value,          # patrón textual
            agent=agente.value,            # agente textual
            procedimiento=procedimiento,
            include_service_catalog=include_service_catalog,
        )
        pkg = build_lookup(db=db, req=req) or {}
        blocks = pkg.get("blocks", {}) or {}
        # Normalizamos a str
        return {k: (v or "") for k, v in blocks.items()}

    return CacheCentral.get_or_set(
        db,
        key,
        _compute,
        ttl=ttl_seconds,
        model=None,
        persist=bool(getattr(settings, "PROMPT_BLOCKS_CACHE_PERSIST_TO_DB", False)),
    ) or {}


def compose_block(
    db: Session,
    *,
    empresa_id: Optional[str],
    locale: Optional[str],
    patron: PatronEnum,
    agente: AgenteEnum,
    kind: str,
    procedimientos: list[str],
    ttl_seconds: int = 300,
    trace_id: Optional[str] = None,
) -> str:
    """
    Construye un único bloque de tipo `kind` (p.ej. 'tactical') combinando
    varios procedimientos del agente.

    Para cada procedimiento:
      - Se consultan (con caché) los prompt_blocks que aplican a ese procedimiento.
      - Se extrae sólo el bloque del tipo solicitado (kind).
      - Se añade en orden al resultado final.

    El orden en la lista `procedimientos` determina el orden final del prompt.

    No hay merge interno: simplemente se concatenan las partes existentes.
    """
    parts: list[str] = []

    for proc in procedimientos:
        proc = (proc or "").strip()
        if not proc:
            continue
        pkg = _get_db_blocks_cached(
            db,
            empresa_id=empresa_id,
            locale=locale,
            patron=patron,
            agente=agente,
            procedimiento=proc,
            ttl_seconds=ttl_seconds,
            trace_id=trace_id,
        )

        text = pkg.get(kind, "") or ""
        if text.strip():
            logger.info(
                _pmsg("[prompt_vars] Procedimiento encontrado: %s (kind=%s)", trace_id),
                proc,
                kind,
                extra=_prompt_extra(trace_id),
            )
        # Fallback: si es un procedimiento 02:<...> sin bloque, intenta 02:base
        if not text.strip() and proc.startswith("02:") and proc != "02:base":
            logger.info(
                _pmsg("[prompt_vars] Procedimiento sin bloque, usando fallback a 02:base: %s (kind=%s)", trace_id),
                proc,
                kind,
                extra=_prompt_extra(trace_id),
            )
            pkg_base = _get_db_blocks_cached(
                db,
                empresa_id=empresa_id,
                locale=locale,
                patron=patron,
                agente=agente,
                procedimiento="02:base",
                ttl_seconds=ttl_seconds,
                trace_id=trace_id,
            )
            text = pkg_base.get(kind, "") or ""
            if text.strip():
                logger.info(
                    _pmsg("[prompt_vars] Fallback encontrado: 02:base (kind=%s)", trace_id),
                    kind,
                    extra=_prompt_extra(trace_id),
                )

        if text.strip():
            parts.append(text.strip())

    return "\n\n".join(parts)


def build_prompt_vars(
    *,
    db: Session,
    empresa_id: Optional[str],
    locale: Optional[str],
    chat_mode: Optional[str] = None,
    patron: PatronEnum,
    agente: AgenteEnum,
    # ENTRADAS explícitas NO cacheadas aquí:
    tools_catalog_text: Optional[str] = None,     # catálogo de tools (solo normal)
    business_catalog_text: Optional[str] = None,  # catálogo de negocio
    llm_ctx_text: Optional[str] = None,           # bloque LLM_CTX ya serializado (p.ej. JSON)
    summary_text: Optional[str] = None,           # resumen si lo tienes
    # control
    cache_ttl_seconds: int = 120,
    wrap_tags: bool = True,
    hints: Optional[str] = None,
    procedimiento: Optional[str] = None,          # indica el procedimiento táctico a cargar
    reinforce_procedimiento: Optional[str] = None,  # bloque táctico extra (p.ej. 05:reinforce)
    sys_injected: Optional[list[str]] = None,
    trace_id: Optional[str] = None,
) -> Dict[str, str]:
    """
    Construye los slots del prompt para un agente específico dentro de un patrón.

    Etapas:

    1. Validación:
       Verifica que el agente está habilitado dentro del patrón (PATRON_AGENTES).

    2. Determinación de bloques aplicables:
       Se consulta AGENTE_BLOQUES[agente] para saber si este agente utiliza
       SYSTEM_CORE / STYLE / TACTICAL.

    3. Recuperación de bloques base desde BBDD:
       Se obtiene el paquete 'base' de bloques (procedimiento='base'),
       ya fusionado por build_lookup (base + overrides).

    4. Construcción del bloque system_core y style:
       Se extraen directamente del paquete base si el agente los usa.

    5. Construcción del bloque táctico:
       - Se define una secuencia de procedimientos (01, 02, 03).
       - Si se indica `procedimiento`, se usa como 02:<procedimiento>.
         Si no, se usa 02:base.
       - Para cada procedimiento se obtiene su bloque táctico (caché).
       - Se concatenan todos en orden.
       - Si existe `hints`, se antepone como "[HINT MAXIMA PRIORIDAD]...".

    6. Inserción del INTENT_OBJECT_CANON:
       Si el agente usa táctica, se añade al final del bloque táctico
       el canon dinámico devuelto por get_intent_object_canon().

    7. Inserción de catálogos y bloques externos:
       tools_catalog_text, business_catalog_text, llm_ctx_text, summary_text.

    8. Wrap opcional:
       Cada bloque externo (tools, knowledge, llm_ctx) se envuelve
       entre [TAG]... según wrap_tags.

    9. Selección final de slots:
       AGENTE_SLOTS[agente] indica qué bloques deben usarse en el prompt
       para este agente.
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
    usa_style = BloqueEnum.STYLE in bloques_agente
    usa_tactical = BloqueEnum.TACTICAL in bloques_agente
    usa_render = BloqueEnum.RENDER in bloques_agente

    # 2) Obtener bloques desde BBDD (cacheados), para SYSTEM y STYLE (procedimiento base)
    db_blocks = _get_db_blocks_cached(
        db,
        empresa_id=str(empresa_id) if empresa_id else None,
        locale=locale,
        patron=patron,
        agente=agente,
        procedimiento="base",
        ttl_seconds=cache_ttl_seconds,
        trace_id=trace_id,
    )

    # 3) Construcción de bloques system/style/tactical (base + BBDD) según agente

    # SYSTEM_CORE
    if usa_system_core:
        system_core = db_blocks.get(BloqueEnum.SYSTEM_CORE.value, "")
        # Override opcional: modo test → intentar cargar bloque consultor SOLO para system_core
        if chat_mode == "test":
            db_blocks_consultor = _get_db_blocks_cached(
                db,
                empresa_id=str(empresa_id) if empresa_id else None,
                locale=locale,
                patron=patron,
                agente=agente,
                procedimiento="consultor",
                ttl_seconds=cache_ttl_seconds,
                trace_id=trace_id,
            )
            consultor_block = db_blocks_consultor.get(BloqueEnum.SYSTEM_CORE.value, None)
            if consultor_block:
                logger.info(
                    _pmsg("[prompt_vars] Usando system_core consultor (chat_mode=test)", trace_id),
                    extra=_prompt_extra(trace_id),
                )
                system_core = consultor_block or system_core
    else:
        system_core = ""

    # STYLE
    if usa_style:
        style_block = db_blocks.get(BloqueEnum.STYLE.value, "")
    else:
        style_block = ""

    # STYLE
    if usa_render:
        render_block = db_blocks.get(BloqueEnum.RENDER.value, "")
    else:
        render_block = ""

    # TACTICAL
    tactical_block = ""
    if usa_tactical:
        procedimientos_list: list[str] = ["01:reglas"]
        if procedimiento:
            proc = procedimiento.strip()
            if proc.count(":") >= 2:
                proc_base = ":".join(proc.split(":")[:2])
                procedimientos_list.append(f"02:{proc_base}")
            procedimientos_list.append(f"02:{proc}")
            logger.info(
                _pmsg("[prompt_vars] Usando procedimiento táctico específico: %s", trace_id),
                procedimiento,
                extra=_prompt_extra(trace_id),
            )
        else:
            procedimientos_list.append("02:base")
        procedimientos_list.append("03:reglas")

        tactical_block = compose_block(
            db,
            empresa_id=empresa_id,
            locale=locale,
            patron=patron,
            agente=agente,
            kind=BloqueEnum.TACTICAL.value,
            procedimientos=procedimientos_list,
            ttl_seconds=cache_ttl_seconds,
            trace_id=trace_id,
        )

        if hints:
            hint_block = f"[HINT MAXIMA PRIORIDAD]\n{hints}\n"
            tactical_block = _concat(hint_block, tactical_block)

        if tactical_block.strip():
            logger.info(
                _pmsg("[prompt_vars] Tactical block final (chars=%s): %s", trace_id),
                len(tactical_block),
                (tactical_block[:10000] + "...") if len(tactical_block) > 10000 else tactical_block,
                extra=_prompt_extra(trace_id),
            )

    # TACTICAL extra (reinforce)
    reinforce_block = ""
    if usa_tactical and reinforce_procedimiento:
        reinforce_block = compose_block(
            db,
            empresa_id=empresa_id,
            locale=locale,
            patron=patron,
            agente=agente,
            kind=BloqueEnum.TACTICAL.value,
            procedimientos=[reinforce_procedimiento],
            ttl_seconds=cache_ttl_seconds,
            trace_id=trace_id,
        )

    # 🔹 INTENT_OBJECT_CANON dinámico SOLO para orquestador
    if usa_tactical and agente == AgenteEnum.ORQUESTADOR:
        try:
            intent_object_canon = get_intent_object_canon(logger=logger)
            #logger.info("Canon intent-object: %s.", intent_object_canon)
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
                "NUNCA inventes nuevos INTENT ni nuevos OBJECT.\n"
            )
            tactical_block = _concat(tactical_block, extra_tactical)
            #logger.info("LLM:INTENT_OBJECT_CANON:%s",canon_str,extra={"pretty":"True"})

    # 4) catálogos (entradas) — independientes del agente/patrón
    tools_catalog_block = (tools_catalog_text or "").strip()
    knowledge_block = (business_catalog_text or "").strip()

    # 5) llm_ctx + summary (entradas)
    llm_ctx_block = (llm_ctx_text or "").strip()
    summary_block = (summary_text or "").strip()

    # 6) Wrapping opcional
    if wrap_tags:
        if tools_catalog_block:
            tools_catalog_block =   tools_catalog_block
        if tactical_block:
            tactical_block = _wrap("TACTICAL", tactical_block)
        if reinforce_block:
            reinforce_block = _wrap("REINFORCE", reinforce_block)
        if knowledge_block:
            knowledge_block = _wrap("KNOWLEDGE", knowledge_block)
        if llm_ctx_block:
            llm_ctx_block = _wrap("LLM_CTX", llm_ctx_block)
        if render_block:
            render_block = _wrap("RENDER", render_block)

    full_vars = {
        "system_core":        system_core,
        "style_block":        style_block,
        "tactical_block":     tactical_block,
        "tools_catalog_block": tools_catalog_block,
        "knowledge_block":     knowledge_block,
        "llm_ctx_block":       llm_ctx_block,
        "summary_block":       summary_block,
        "runtime_guardrail_block": sys_injected,
        "render_block":       render_block,  # Placeholder para futuro bloque de rendering    
        "reinforce_block":    reinforce_block,
    }

    # 7) Selección final de slots según el agente
    slots_finales = AGENTE_SLOTS.get(agente, [])
    vars_finales = {k: full_vars[k] for k in slots_finales if k in full_vars}

    return vars_finales
