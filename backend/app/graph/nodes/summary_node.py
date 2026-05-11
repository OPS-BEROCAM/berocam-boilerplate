from __future__ import annotations
from typing import Dict, Any, List, Optional, Iterable
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage, BaseMessage, ToolMessage
# OJO: ChatMessage de langchain_core no siempre existe; si usas tu modelo ORM,
# simplemente elimina la importación de ChatMessage o haz un isinstance seguro.
try:
    from langchain_core.messages import ChatMessage  # opcional
except Exception:
    ChatMessage = None  # para isinstance seguro

from app.services.llm import llm_summarizer
from app.services.langfuse import build_langchain_config
import logging
from app.utils.logger import logger

log_prefix = "SUMMARIZE:"
# --- helpers ---

def _is_system_like(m) -> bool:
    # 1) Clase específica
    from langchain_core.messages import SystemMessage as _SysMsg
    if isinstance(m, _SysMsg):
        return True
    # 2) ChatMessage con rol system (si existe ese tipo)
    if ChatMessage is not None and isinstance(m, ChatMessage) and getattr(m, "role", None) == "system":
        return True
    # 3) Atributos alternativos
    role = getattr(m, "role", None) or getattr(m, "type", None)
    if role == "system":
        return True
    if (getattr(m, "additional_kwargs", {}) or {}).get("role") == "system":
        return True
    return False


def _format_dialogue(filtered: List[BaseMessage]) -> str:
    """
    Formatea como:
      User: ...
      Assistant: ...
    Deduplica consecutivos idénticos para bajar ruido.
    """
    lines: List[str] = []
    prev = None
    for m in filtered:
        role = "User" if isinstance(m, HumanMessage) else "Assistant"
        content = (getattr(m, "content", "") or "").strip()
        if not content:
            continue
        line = f"{role}: {content}"
        if line != prev:
            lines.append(line)
            prev = line
    return "\n".join(lines)


def summary_node_factory(
    keep_last: int = 8,
    *,
    block_size: int = 16,  # <<=== NUEVO: tamaño de bloque
    strip_system: bool = True,
    include_tools: bool = False,
    include_ai_with_tool_calls: bool = False,
    drop_names: Iterable[str] = ("apply_write_tool",),
):
    """
    - Resume en bloques de `block_size` todos los mensajes salvo los últimos `keep_last`.
    - Filtros previos a cada bloque:
        * strip_system=True → excluye SystemMessage
        * include_tools=False → excluye ToolMessage
        * include_ai_with_tool_calls=False → excluye AI solo con tool_calls sin content
        * drop_names → excluye mensajes con name en esta lista (ej. apply_write_tool)
    - Resumen acumulativo: cada bloque usa el 'Resumen previo' resultante del bloque anterior.
    - Actualiza memory.rolling_summary + covered_upto_msg_id + covered_upto_turn
    """

    drop_names_set = set(drop_names or ())

    def _is_noise(m: BaseMessage) -> bool:
        # 1) Por tipo
        if strip_system and _is_system_like(m):
            return True
        if (not include_tools) and isinstance(m, ToolMessage):
            return True
        # 2) Por nombre
        name = getattr(m, "name", None) or (getattr(m, "additional_kwargs", {}) or {}).get("name")
        if name and name in drop_names_set:
            return True
        # 3) AI con tool_calls sin content (si no queremos incluirlos)
        if isinstance(m, AIMessage):
            tool_calls = getattr(m, "tool_calls", None)
            if tool_calls and not include_ai_with_tool_calls:
                content = (getattr(m, "content", None) or "").strip()
                if not content:
                    return True
        # 4) Vacíos
        content = (getattr(m, "content", None) or "").strip()
        if not content:
            return True
        return False

    def _summary_node(state: Dict[str, Any]) -> Dict[str, Any]:
        mem: Dict[str, Any] = state.setdefault("memory", {})
        runnable_ctx = state.get("runnable") or {}
        invoke_config = build_langchain_config(
            callbacks=runnable_ctx.get("callbacks"),
            metadata={
                **dict(runnable_ctx.get("trace_metadata") or {}),
                "node": "summary",
            },
        )
        # Corrección: el rolling summary previo vive en "rolling_summary"
        prev_summary: str = (mem.get("rolling_summary") or "").strip()
        covered_upto: Optional[str] = mem.get("covered_upto_msg_id")

        msgs: List[BaseMessage] = state.get("messages", []) or []
        if len(msgs) <= keep_last:
            return {}  # nada que resumir

        # Determinar desde dónde cubrir (covered_upto → start_idx)
        start_idx = 0
        if covered_upto:
            for i, m in enumerate(msgs):
                if getattr(m, "id", None) == covered_upto:
                    start_idx = i + 1
                    break

        # Rango a cubrir, dejando sin tocar los últimos keep_last
        end_idx = max(0, len(msgs) - keep_last)
        to_cover = msgs[start_idx:end_idx]
        if not to_cover:
            return {}

        # Procesar en bloques de block_size
        new_summary = prev_summary
        last_cov_id = covered_upto

        # Itera bloques consecutivos
        for i in range(0, len(to_cover), max(1, block_size)):
            block = to_cover[i : i + block_size]
            # Filtrado por bloque
            filtered = [m for m in block if not _is_noise(m)]
            if not filtered:
                # No hay nada que resumir en este bloque; avanza el covered igualmente
                last_cov_id = getattr(block[-1], "id", None) or last_cov_id
                continue

            dialogue = _format_dialogue(filtered)
            if not dialogue.strip():
                last_cov_id = getattr(block[-1], "id", None) or last_cov_id
                continue

            prompt = [
                SystemMessage(content=(
                    "Eres un asistente que condensa diálogo entre un agente de servicios y un usuario en un resumen breve, factual y acumulativo. "
                    "Actualiza datos clave si aparecen (nombre, contacto, dirección, fechas, solicitudes, etc.). "
                    "No repitas literal; integra lo nuevo sobre el resumen previo. Redacta de forma neutra y concisa."
                )),
                HumanMessage(content=f"Resumen previo:\n{new_summary}\n\nNuevo diálogo:\n{dialogue}\n\nActualiza el resumen:")
            ]

            # Log (si quieres, reduce verbosidad para evitar falsos positivos del filtro)
            try:
                logger.info("%sSummarizer prompt (bloque) %s",log_prefix,prompt, extra={"topic": "summary", "pretty": False})
            except Exception:
                pass

            try:
                ai = llm_summarizer.invoke(prompt, config=invoke_config)
                candidate = (ai.content or "").strip()
                if candidate:
                    new_summary = candidate  # acumulativo
            except Exception as e:
                # Si un bloque falla, seguimos con el siguiente manteniendo el summary actual
                try:
                    logger.error("%s Error en resumen de bloque",log_prefix, extra={"topic": "summary_err", "error": repr(e)})
                except Exception:
                    pass

            # Avanzar cobertura al último mensaje del bloque
            last_cov_id = getattr(block[-1], "id", None) or last_cov_id

        # Si después de todos los bloques no cambió nada, no devolvemos update vacío:
        if (new_summary or prev_summary) and last_cov_id:
            return {
                "memory": {
                    "rolling_summary": new_summary if new_summary else prev_summary,
                    "covered_upto_msg_id": last_cov_id,
                    "covered_upto_turn": state.get("turn_no", 0),
                }
            }

        return {}

    return _summary_node
