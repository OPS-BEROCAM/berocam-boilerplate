from __future__ import annotations
from typing import Any, Dict, List, Set, Tuple
import logging
import unicodedata
from uuid import uuid4
from copy import deepcopy

import re

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from app.graph.state.state_types import  CLEAN_AND_ADD_KEY, CLEAN_AND_ADD_VAL

from app.graph.state.state_types import LGState
from app.graph.make_tools import is_confirmed
from app.graph.flags import VALID_FLAGS as f
from app.utils.logger import logger

# ⬇️ helpers del flujo de confirmación
from app.graph.utils.confirm_flow import (
    get_pending, set_pending_collecting_delta, set_pending_confirm_delta, 
    is_write_tool, validate_args_unified, build_ask_spec_from_schema, canon
)



import json
from typing import Any, Dict
from langchain_core.messages import AIMessage

from app.utils.logger import logger
from app.graph.make_tools import first_missing_flag_for_intent_object, _extract_metadata
from app.graph.utils.hints import build_hint_for_intent_and_flag


GENERIC_DISALLOWED_MSG = (
    "Has invocado tools no permitidas. No repitas tu última acción. Revisa y sigue estrictamente el procedimiento"
)

 

from typing import Any, Dict, List, Optional, Sequence, Set


def build_supervisor_message(
    blocked_tools: list,
    deprioritized_tools: list,
    hint: str,
) -> str:
    """
    Construye el texto para un SystemMessage supervisor que informa al LLM de:

    - tool_calls BLOQUEADAS por estado (no permitidas ahora),
    - tool_calls DESPRIORIZADAS por política de una sola tool activa,
    - e incluye un hint para guiar la siguiente acción.

    blocked_tools: lista de nombres de tools bloqueadas por estado actual.
    deprioritized_tools: lista de nombres de tools que son válidas en general,
                         pero que NO deben usarse en este momento por política.
    hint: texto adicional para guiar al LLM.
    """

    # Sección de bloqueadas por estado actual
    if blocked_tools:
        blocked_lines = [
            f"- tool={name} → motivo: no permitida en el estado actual del flujo"
            for name in blocked_tools
        ]
        blocked_block = "\n".join(blocked_lines)
        blocked_text = (
            "Tools BLOQUEADAS (no se pueden usar en este estado):\n\n"
            f"{blocked_block}\n\n"
            "Motivo general: el estado actual del flujo NO permite ejecutar estas herramientas."
        )
    else:
        blocked_text = (
            "No hay tools bloqueadas explícitamente por estado en este momento."
        )

    # Sección de despriorizadas por política de una sola tool
    if deprioritized_tools:
        deprio_lines = [
            f"- tool={name} → motivo: despriorizada por política de una sola tool activa"
            for name in deprioritized_tools
        ]
        deprio_block = "\n".join(deprio_lines)
        deprio_text = (
            "Tools DESPRIORIZADAS (válidas en general, pero NO deben usarse ahora):\n\n"
            f"{deprio_block}\n\n"
            "Motivo general: ya hay un flujo principal activo. "
            "Estas tools solo podrán usarse cuando el flujo actual termine o el supervisor lo permita."
        )
    else:
        deprio_text = (
            "No hay tools despriorizadas por política en este momento."
        )

    msg = f"""
[SUPERVISOR_TOOLS]
{blocked_text}

{deprio_text}

Normas obligatorias a partir de ahora:
1) No propongas tools bloqueadas mientras el estado actual no lo permita.
2) No uses tools despriorizadas mientras exista un flujo principal activo.
3) Respeta siempre la intención funcional (INTENT y OBJECT) y el procedimiento vigente.
4) Si faltan datos → pregunta al usuario en modo 'collecting'.
5) Si ya tienes datos suficientes → usa SOLO una tool coherente con el estado actual y la política.

{hint.strip()}

Tu siguiente mensaje debe ajustarse estrictamente a estas normas.
[/SUPERVISOR_TOOLS]
"""
    return msg.strip()



def _as_list(x: Any) -> List[str]:
    """
    Normaliza un valor a lista de strings.
    - None -> []
    - "foo" -> ["foo"]
    - [..], (..), {..} -> lista de strings
    - cualquier otro tipo -> [str(x)]
    """
    if x is None:
        return []
    if isinstance(x, str):
        return [x]
    if isinstance(x, (list, tuple, set)):
        return [str(v) for v in x if v]
    return [str(x)]


def order_write_calls_by_final_flags(
    write_calls: Sequence[Dict[str, Any]],
    flags: Sequence[str],
    tools_meta: Dict[str, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Reordena la lista de write tool_calls según sus `final_flags` y los flags actuales.

    Criterio:
      - Para cada tool, miramos meta["final_flags"] (normalizado por `_extract_metadata`).
      - Si ALGUNA de sus final_flags NO está en `flags` => tool "útil" (aún no aplicada).
      - Si TODAS sus final_flags ya están en `flags` => tool "redundante".
      - Devuelve primero todas las útiles (en el orden original),
        y después todas las redundantes (también en su orden original).

    Esto NO decide si el flujo está completo, solo evita repetir pasos ya hechos.
    """
    flags_set: Set[str] = set(flags or [])

    useful: List[Dict[str, Any]] = []
    redundant: List[Dict[str, Any]] = []

    for tc in write_calls:
        name = tc.get("name")
        meta = tools_meta.get(name, {}) or {}
        final_flags = _as_list(meta.get("final_flags"))

        # Sin final_flags declaradas => consideramos la tool como "útil" por defecto
        if not final_flags:
            useful.append(tc)
            continue

        # ¿Al menos una flag que esta tool produciría aún no está activa?
        if any(ff not in flags_set for ff in final_flags):
            useful.append(tc)
        else:
            redundant.append(tc)

    ordered = useful + redundant

    # Log opcional
    try:
        from app.utils.logger import logger
        logger.info(
            "order_write_calls_by_final_flags: flags=%s, ordered=%s",
            list(flags_set),
            [tc.get("name") for tc in ordered],
        )
    except Exception:
        pass

    return ordered

# TOOLS PRIORITY: elige una sola write_tool en base a final_flags
def pick_write_call(
    write_calls: Sequence[Dict[str, Any]],
    flags: Sequence[str],
    tools_meta: Dict[str, Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """
    Selecciona de forma GENÉRICA qué write_tool ejecutar cuando el LLM devuelve
    varias en el mismo turno.

    - Si solo hay una -> la devuelve tal cual.
    - Si hay varias:
        * Se reordenan con `order_write_calls_by_final_flags` (útiles primero).
        * Devuelve la PRIMERA de la lista reordenada.

    No decide si el flujo está "terminado", solo cuál write ejecutar en este turno.
    """
    if not write_calls:
        return None
    if len(write_calls) == 1:
        return write_calls[0]

    ordered = order_write_calls_by_final_flags(write_calls, flags, tools_meta)
    chosen = ordered[0] if ordered else None

    logger.info(
        "TOOLS PRIORITY pick_write_call: flags=%s, candidates=%s, chosen=%s",
        list(flags or []),
        [tc.get("name") for tc in write_calls],
        chosen.get("name") if chosen else None,
    )
    return chosen


def build_hint_or_disallowed_message(ai: AIMessage, state: Dict[str, Any], gen_int="", gen_obj="")-> str:
    """
    Devuelve:
      - Un hint específica si en el AIMessage hay un apply_write_tool(tool='get_hint')
        con intent/object válidos.
      - Si no hay get_hint o está mal formado, devuelve el mensaje genérico de        tools no permitidas.
 
    """
    flags = state.get("flags") or []

    for tc in getattr(ai, "tool_calls", []) or []:
        try:
            
            name = tc.get("name")
            raw_args = tc.get("args") or "{}"

        except Exception:
            continue

        if name != "apply_write_tool":
            continue

        # Parseamos args de apply_write_tool
        try:
            args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
        except Exception:
            logger.exception("build_hint_or_disallowed_message: args inválidos: %r", raw_args)
            continue

        tool_name = (args.get("tool") or "").strip()
        decision = (args.get("decision") or "").strip().lower()

        # Sólo nos interesa apply_write_tool(tool="get_hint") con decisión afirmativa
        # if tool_name != "get_hint" or decision not in {"yes", "ask_confirm"}:
        #     continue

        intent = (args.get("intent") or args.get("INTENT") or "").strip()
        obj = (args.get("object") or args.get("OBJECT") or "").strip()

        if not intent or not obj:
            if gen_int and gen_obj:
                intent = gen_int
                obj = gen_obj
            else:
                continue

        intent_object = f"{intent}:{obj}"
        logger.info("HINT: intent:obj: %s",intent_object)
        # Flag que falta para habilitar la tool real asociada a ese intent_object
        missing_flag = first_missing_flag_for_intent_object(
            intent_object,
            flags=flags
        )


        if not missing_flag:
            # No falta ninguna flag → hint de “ya puedes avanzar”
            return (
                "El runtime indica que ya dispones de las condiciones necesarias "
                f"para avanzar con la intención {intent} sobre {obj}. "
                "Propón al usuario el siguiente paso natural en la secuencia funcional "
                "o ejecuta la tool de escritura adecuada a través del ciclo de confirmación."
            )

        # Hint específica por (intent_object, flag) o fallback por flag
        #hint = build_hint_for_intent_and_flag(intent_object, missing_flag)
        hint = "Sigue estrictamente las normas del bloque [BLOQUE: TACTICAL]."
        if not hint:
            hint = (
                f"Indica  al usuario que tienes problemas para atender su solicitud y ofrécele  contactar con una persona. Lanaz help_request_tool "
            )
        logger.info("HINT: LLM MESSAGE: %s",hint)
        return hint

    # Si no hemos encontrado ningún get_hint válido → mensaje genérico
    return GENERIC_DISALLOWED_MSG


log_prefix = "STRIP"


# --- helper corto
def _has_human_text(content: Any) -> bool:
    if isinstance(content, str):
        return bool(content.strip())
    if isinstance(content, list):  # partes tipo OpenAI
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text" and str(part.get("text","")).strip():
                return True
    return False

# ---------------------------------------------------------------------
# [WHY-LOG] helpers de logging/stripping why
# ---------------------------------------------------------------------
def _parse_reason_text(r: str) -> dict:
    """Extrae INTENT, OBJECT, REASON del texto why (si existe)."""
    try:
        m = re.findall(r"(INTENT|OBJECT|REASON)=([^|]+)", r or "")
        return {k.lower(): v.strip() for k, v in m}
    except Exception:
        return {}

def _extract_why(call_args: Dict[str, Any] | None) -> str | None:
    """
    Devuelve el 'why' si aparece en:
      - call_args['why']
      - call_args['args']['why']
       
    Prioridad: apply_write_tool (top) > apply_write_tool (args)  
    """
    call_args = call_args or {}
    logger.debug(f"{log_prefix}:ARGS TOOL CALL: {call_args}")
    v = call_args.get("why")
    if isinstance(v, str) and v.strip():
        return v.strip()

    inner = call_args.get("args") or {}
    v = inner.get("why")
    logger.debug(f"{log_prefix}:INNCER ARGS TOOL CALL: {call_args}")
    if isinstance(v, str) and v.strip():
        return v.strip()
 
    return "INTENT=desconocida | OBJECT=- | REASON=-"

def _log_and_strip_reason_in_call(call: Dict[str, Any], state: Dict[str, Any], kind: str) -> Dict[str, Any]:
    """
    Loguea el why si viene (en apply_write_tool.args o en args directos)
    y NO lo elimina (solo registra).
    """
    if not isinstance(call, dict):
        return call

    args = dict(call.get("args") or {})
    rr = args.get("why") or (args.get("args") or {}).get("why")
    if rr:
        parsed = _parse_reason_text(rr)
        logger.info(
            "[REASON][%s] tool=%s intent=%s object=%s reason=%s raw=%s",
            kind,
            call.get("name", ""),
            parsed.get("intent", ""),
            parsed.get("object", ""),
            (parsed.get("reason", "")[:200]),
            rr[:200],
        )
        call["args"] = args
    return call


import re

import re
from typing import Tuple, Optional

def extract_intent_object(s: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Extrae INTENT y OBJECT de un string del tipo:
    'INTENT=<a> | OBJECT=<b> | REASON=... | STAGE=...'

    Devuelve:
        (intent, object)
    o (None, None) si no se encuentran.
    """
    pattern = r"INTENT\s*=\s*([^|]+?)\s*\|\s*OBJECT\s*=\s*([^|]+?)\s*(?:\||$)"
    m = re.search(pattern, s)
    if not m:
        return None, None

    intent = m.group(1).strip()
    obj = m.group(2).strip()

    return intent, obj




# ---------------------------------------------------------------------
# RESOLUCIÓN DE PRIORIDAD (level, priority)
# ---------------------------------------------------------------------
def _prefer_prereq_write(calls: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    calls = list(calls or [])
    if not calls:
        return calls
    def _num(v, default=float("inf")) -> float:
        try: return float(v)
        except Exception: return default
    min_level = min(_num(c.get("level")) for c in calls)
    lvl_filtered = [c for c in calls if _num(c.get("level")) == min_level]
    min_priority = min(_num(c.get("priority")) for c in lvl_filtered)
    pri_filtered = [c for c in lvl_filtered if _num(c.get("priority")) == min_priority]
    calls[:] = pri_filtered
    return calls


# ---------------------------------------------------------------------
# NODO STRIP
# ---------------------------------------------------------------------
def strip_toolcalls_node_factory(get_tools_from_state):

    def _node(state: LGState) -> Dict[str, Any]:

        # helpers internos
  

        def _decision(tc):
            dec = ((tc.get("args") or {}).get("decision") or "").lower()
            return "revise" if dec == "" else dec

        def _new_tool_id(prefix="tc"):
            return f"{prefix}_{uuid4().hex}"

        def _check_confirm_readiness(tool, raw_args, state, name: str) -> tuple[bool, list]:
            outcome = validate_args_unified(tool, raw_args, state)
            if outcome.ok:
                logger.info(f"{log_prefix} :: {name} args={outcome.args_norm}")
                return True, []
            ask_spec = build_ask_spec_from_schema(tool, outcome, state)
            #fields_to_ask = outcome.missing if outcome.reason == "missing" else outcome.suggest_fields
            logger.info(f"{log_prefix}:CONFIRM TOOL WRITE Not Ready: {name} faltan={ask_spec}")
            return False, ask_spec

        def _semantic_filter_id_args(raw_args: Any, state: LGState, tool_name: str) -> Any:
            """
            Guard semántico de ids basado en contexto:
            - Descubre de forma dinámica IDs disponibles recorriendo refs.* (listas/dicts).
            - Para cada campo *_id, valida contra el conjunto de IDs del tipo detectado.
            - Si no encaja, elimina el valor para forzar ask_spec.
            - Si llega un UUID con ruido, intenta rescatar el UUID válido embebido.
            """
            if not isinstance(raw_args, dict):
                return raw_args

            refs = state.get("refs") if isinstance(state.get("refs"), dict) else {}

            def _norm_token(s: Any) -> str:
                if s is None:
                    return ""
                t = unicodedata.normalize("NFKD", str(s))
                t = "".join(ch for ch in t if not unicodedata.combining(ch))
                t = t.lower().strip()
                t = re.sub(r"[^a-z0-9_]+", "_", t)
                t = re.sub(r"_+", "_", t).strip("_")
                return t

            def _token_variants(token: str) -> Set[str]:
                tok = _norm_token(token)
                if not tok:
                    return set()
                base: Set[str] = {tok}
                if tok.endswith("es") and len(tok) > 3:
                    base.add(tok[:-2])
                if tok.endswith("s") and len(tok) > 2:
                    base.add(tok[:-1])
                out = set(base)
                for b in list(base):
                    out.add(f"{b}s")
                    out.add(f"{b}es")
                return out

            token_to_ids: Dict[str, Set[str]] = {}

            def _index_ids(path_tokens: Set[str], items: Any) -> None:
                if not isinstance(items, list):
                    return
                for item in items:
                    if not isinstance(item, dict):
                        continue

                    item_tokens = set(path_tokens)
                    for k in item.keys():
                        k_n = _norm_token(k)
                        if k_n.endswith("_id"):
                            item_tokens.update(_token_variants(k_n[:-3]))

                    id_values: Set[str] = set()
                    for k, v in item.items():
                        k_n = _norm_token(k)
                        if (k_n == "id" or k_n.endswith("_id")) and v is not None:
                            vs = str(v).strip()
                            if vs:
                                id_values.add(vs)

                    if not id_values:
                        continue

                    for tok in item_tokens:
                        if not tok or tok in {"ctx", "raw", "list", "lists", "view", "views", "selected"}:
                            continue
                        token_to_ids.setdefault(tok, set()).update(id_values)

            def _walk(node: Any, path: Tuple[str, ...] = ()) -> None:
                if isinstance(node, dict):
                    for k, v in node.items():
                        k_n = _norm_token(k)
                        next_path = path + ((k_n,) if k_n else ())
                        if isinstance(v, list):
                            path_tokens: Set[str] = set()
                            for seg in next_path:
                                for part in seg.split("_"):
                                    if not part:
                                        continue
                                    path_tokens.update(_token_variants(part))
                            _index_ids(path_tokens, v)
                            for it in v:
                                _walk(it, next_path)
                        else:
                            _walk(v, next_path)
                elif isinstance(node, list):
                    for it in node:
                        _walk(it, path)

            _walk(refs)

            out = deepcopy(raw_args)
            for key in list(out.keys()):
                key_l = str(key).strip().lower()
                if key_l != "id" and not key_l.endswith("_id"):
                    continue
                field_token = key_l[:-3] if key_l.endswith("_id") else key_l
                if not field_token or field_token in {"id", "uuid"}:
                    continue
                allowed: Set[str] = set()
                for t in _token_variants(field_token):
                    allowed.update(token_to_ids.get(t, set()))
                if not allowed:
                    continue
                value = out.get(key)
                value_s = str(value).strip() if value is not None else ""
                if not value_s:
                    logger.info(
                        f"{log_prefix}: semantic id filter dropped tool={tool_name} field={key} value={value_s!r}"
                    )
                    out.pop(key, None)
                    continue

                # Acepta diferencias de mayúsculas/minúsculas para UUID.
                allowed_lower = {a.lower(): a for a in allowed}
                if value_s in allowed:
                    continue
                if value_s.lower() in allowed_lower:
                    out[key] = allowed_lower[value_s.lower()]
                    logger.info(
                        f"{log_prefix}: semantic id filter normalized case tool={tool_name} field={key} value={value_s!r} -> {out[key]!r}"
                    )
                    continue

                # Parche mínimo: si llega un UUID con ruido (p. ej. un carácter extra),
                # intenta rescatar el UUID válido contenido en el texto.
                uuid_match = re.search(
                    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}",
                    value_s,
                )
                if uuid_match:
                    candidate = uuid_match.group(0)
                    if candidate in allowed:
                        out[key] = candidate
                        logger.info(
                            f"{log_prefix}: semantic id filter rescued uuid tool={tool_name} field={key} value={value_s!r} -> {candidate!r}"
                        )
                        continue
                    if candidate.lower() in allowed_lower:
                        out[key] = allowed_lower[candidate.lower()]
                        logger.info(
                            f"{log_prefix}: semantic id filter rescued uuid(case) tool={tool_name} field={key} value={value_s!r} -> {out[key]!r}"
                        )
                        continue

                if value_s not in allowed:
                    logger.info(
                        f"{log_prefix}: semantic id filter dropped tool={tool_name} field={key} value={value_s!r}"
                    )
                    out.pop(key, None)
            return out

        # -----------------------------------------------------------------
        # Corrige decisión y crea apply_write_tool
        # -----------------------------------------------------------------
        def _resolve_apply_write_message(call: Dict[str, Any], fallback: str = "") -> str:
            """
            Conserva el message original de apply_write_tool si viene en la call.
            Evita sobrescribirlo con ai.content (que suele venir vacío en turnos con tool_calls).
            """
            if not isinstance(call, dict):
                return fallback or ""

            if call.get("name") != "apply_write_tool":
                return fallback or ""

            args = call.get("args") or {}
            if not isinstance(args, dict):
                return fallback or ""

            for key in ("message", "message_to_user"):
                val = args.get(key)
                if isinstance(val, str) and val.strip():
                    return val

            return fallback or ""

        def _get_new_decission(wt_name, wt_args, call, state, id, reason,message,stage_pending="") -> Tuple[Dict[str, Any], List[Any]| None]:
            """
            Normaliza la decisión del LLM para un write tool y construye la call
            `apply_write_tool` con la decisión ajustada.

            Pasos:
            - Valida args de la tool: si faltan, genera ask_spec y fuerza revise
              (salvo que el LLM pidiera cancelar).
            - Detecta si la tool requiere confirmación (Runtime/Tool/Acceptance)
              y, según flags/stage, convierte la decisión en ask_confirm o yes.
            - Si todo está listo y no se requiere confirmación, respeta la decisión
              original (yes/ask_cancel), salvo que venga "revise" → se convierte a yes.
            - Devuelve una tool call apply_write_tool con args canonizados,
              incluyendo ask_spec si existe.
            """
            wt_args = _semantic_filter_id_args(wt_args, state, wt_name)
            tool = by_name.get(wt_name)
            ready, ask_spec = _check_confirm_readiness(tool, wt_args, state, wt_name)
            d = _decision(call)
            req_conf = is_confirmed(wt_name)
            if req_conf not in {"Runtime", "None", "Tool","Acceptance"}:
                logger.info(f"{log_prefix}: Inconsistencia en {wt_name} en tipo de confirmación:{req_conf}")

            st = list(state.get("flags", []) or [])
            
            
            flag_conf_required = bool(f.NEEDS_CONFIRMATION    in st)
            logger.info(f"{log_prefix}: {wt_name} Ready:{ready}- Requires Confirm :{req_conf}, LLM decision={d}")

            # Si está listo, no arrastres ask_spec previo
            if ready:
                ask_spec = None

            if ready:
                if req_conf == "Runtime" :   
                    new_dec = "ask_confirm" if d == "revise" else d
                elif req_conf == "Acceptance" :
                    if stage_pending == "confirm_acceptance":
                        if d == "revise":
                            new_dec = "yes"

                        else :
                            new_dec = d
                    else:
                        new_dec = "yes" if d == "revise" else d
                elif req_conf == "Tool":
                    new_dec = "ask_confirm" if flag_conf_required else d
                else:
                    new_dec = "yes" if d in ("revise", "ask_confirm") else d
            else:
                new_dec = "revise" if d != "ask_cancel" else d 
            #reason = _extract_why( wt_args)
            
            tool_message = _resolve_apply_write_message(call, message)

            payload_args = {
                "decision": new_dec,
                "tool": wt_name,
                "args": canon(wt_args),
                "message": tool_message,
                "why": reason,
                
            }
            if ask_spec:
                payload_args["ask_spec"] = ask_spec


            logger.info(f"{log_prefix}: New decision for {wt_name} : {new_dec} with args={payload_args} y ask_spec={ask_spec}      ")  
            return {
                "id": _new_tool_id(),
                "name": "apply_write_tool",
                "args": payload_args,
            }, ask_spec

        # -----------------------------------------------------------------
        # Procesa apply_write_tool entrante o pendiente
        # -----------------------------------------------------------------
        def _process_apply_write_tool(pending, call, state,message) ->Tuple[ Dict[str, Any], Dict[str, Any]| None]:
            """
            Reconcilia la petición actual de `apply_write_tool` con el pending_info.
            - Si hay pending_info para la misma tool, usa sus args/stage para recalcular
              la decisión (ask_confirm/yes/revise/ask_cancel) y devuelve nueva call.
            - Si no hay pending_info, toma tool/args del mensaje actual del LLM.
            - Cuando la tool coincide pero trae args nuevos, se recalcula decisión
              con `_get_new_decission`; si la tool cambia, se genera nueva pending_info
              según corresponda en el flujo superior.
            - Devuelve (nuevo_call, pending_info_delta|None); el delta se usa arriba
              para persistir un nuevo estado pendiente si hace falta.
            """
            if pending.get("stage"):
                wt_name = pending.get("tool")
                wt_args = pending.get("args") 
                reason = pending.get("why")
                logger.info(f"{log_prefix}:wt from pending:{pending}",extra={"pretty":True})
                logger.info(f"{log_prefix}:wt from pending:{reason}")
            else:
                wt_name = call["args"].get("tool")
                wt_args = call["args"].get("args")
                reason = _extract_why(call["args"])
                logger.info(f"{log_prefix}:wt from tool call {reason}")

            id = call.get("id")
            
            
            # Si hay pendiente y es la misma herramienta, continuar
            if pending.get("tool"):
                pending_info = None
                if pending.get("tool") == call["args"].get("tool"):
                    logger.info(f"{log_prefix}:wt from pending  2: {reason}")
                    Wtarg2 = call["args"].get("args")
                    d = _decision(call)
                    nd, ask_spec = _get_new_decission(wt_name, Wtarg2, call, state, id,reason,message,pending.get("stage"))
                    if nd["args"]["decision"] == "yes" and d == "revise" and pending.get("stage")=="confirm_acceptance":
                        logger.info(f"{log_prefix}: Degradamos a confirm: {wt_name}")
                        pending_info = deepcopy(pending)
                        pending_info["stage"] = "confirm_asked"
                    if pending_info and nd["args"]["decision"] !="revise":
                        pending_info["ask_spec"]=ask_spec
                    if pending_info is None and pending.get("ask_spec") != ask_spec:
                        pending_info = deepcopy(pending)
                        pending_info["ask_spec"] = ask_spec


                    return nd, pending_info
                else:
                    logger.info(f"{log_prefix}:  {pending.get('tool')} vs call tool {call['args'].get('tool')}")
                    wtarg2 = deepcopy(wt_args)
                    wtarg2["tool"] = wt_name
                    reason = _extract_why(call["args"])
                    args_payload = {"decision": "ask_cancel", "args": canon(wtarg2)}
                    if reason:
                        args_payload["why"] = reason
                    if message:
                        args_payload["message"] = f"Pregunta si se cancela la acción"
                    return {
                        "id": _new_tool_id(),
                        "name": "apply_write_tool",
                        "args": args_payload,
                        
                    },pending_info

            else:
                # Creación de PENDING INFO 
                if isinstance(wt_args, dict):
                    clean_args = dict(wt_args)
                elif isinstance(wt_args, list):
                    try:
                        clean_args = dict(wt_args)
                    except Exception:
                        clean_args = {}
                else:
                    clean_args = {}
                clean_args.pop("refs", None)
                nd, ask_spec = _get_new_decission(wt_name, wt_args,call, state, id,reason,"","")
                
                if nd["args"]["decision"] in ("ask_confirm", "yes", "no"):
                    req_conf = is_confirmed(wt_name)
                    logger.info(f"{log_prefix}: Modo de confirmación detectado: {req_conf}")

                    pending_info = set_pending_confirm_delta( wt_name, clean_args,"", ask_spec, reason)
                else:
                    pending_info = set_pending_collecting_delta( wt_name, clean_args,"", ask_spec, reason)
                return nd, pending_info

        # -----------------------------------------------------------------
        # MAIN BODY
        # -----------------------------------------------------------------
        gen_int = ""
        gen_obj = ""
        main_flow = "determinar:procedimiento"
        pending_info= None
        msgs: List[BaseMessage] = state.get("messages", [])
        if not msgs or not isinstance(msgs[-1], AIMessage):
            return {"messages": []}

        ai: AIMessage = msgs[-1]
        write_seen = False
        ignored_writes: list[dict] = []
        message = ai.content or ""
        blocked_tools: List[str] = []
        deprioritized_tools: List[str] = []
        allowed_tools, _, _ = get_tools_from_state(state)
        allowed_names: Set[str] = {getattr(t, "name", "") for t in allowed_tools}
        by_name: Dict[str, Any] = {getattr(t, "name", ""): t for t in allowed_tools}


        # Construimos diccionario de metadatos de las tools 
        
        tools_meta: Dict[str, Dict[str, Any]] = {}
        for t in allowed_tools:
            meta = _extract_metadata(t)
            tools_meta[meta["name"]] = meta

        new_refs = {}
        new_flags = list(state.get("flags", []) or [])

        pending = get_pending(state) or {}

        tcalls = ai.tool_calls or []
        logger.info(f"{log_prefix}: TOOL CALLS ORIGINALES:{tcalls}")
        if not tcalls:
            logger.info(f"{log_prefix}: Sin tool_calls; nada que hacer.")
            return {"messages": []}

        # [WHY-LOG] primero: loguear why
        tcalls = [
            _log_and_strip_reason_in_call(
                call=c, state=state,
                kind=("ask_confirm" if c.get("name") == "apply_write_tool" else "direct")
            )
            for c in tcalls
        ]

        filtered_by_name = [tc for tc in tcalls if (tc.get("name") in allowed_names)]
        disallowed_by_name = [tc for tc in tcalls if (tc.get("name") not in allowed_names)]
        # Tools cuyo NOMBRE no está permitido en este estado
        blocked_tools = [tc.get("name") for tc in disallowed_by_name if tc.get("name")]

        # Si es apply_write_tool pero la tool interna no está permitida, la tratamos como bloqueada
        # para forzar supervisor y evitar que pase por el gating normal.
        filtered_sanitized: List[Dict[str, Any]] = []
        for tc in filtered_by_name:
            if tc.get("name") == "apply_write_tool":
                inner_tool = (tc.get("args") or {}).get("tool")
                if inner_tool and inner_tool not in allowed_names:
                    blocked_tools.append(inner_tool)
                    # Se excluye de filtered_by_name para que pueda dispararse el supervisor
                    continue
            filtered_sanitized.append(tc)
        filtered_by_name = filtered_sanitized


        filtered_by_name = _prefer_prereq_write(filtered_by_name)
        logger.info("%s: TOOL CALLS reordenadas :%s", log_prefix, filtered_by_name)



        # TOOLS PRIORITY - BEGIN
        # Normalizamos y priorizamos writes (directas + via apply_write_tool)
        # usando metadatos (final_flags) y las flags actuales.
        write_candidates: List[Dict[str, Any]] = []
        for tc in filtered_by_name:
            name = tc.get("name")
            # Caso apply_write_tool: mirar la tool interna
            if name == "apply_write_tool":
                args = tc.get("args") or {}
                inner_name = (args.get("tool") or "").strip()
                if inner_name and inner_name in allowed_names and is_write_tool(by_name.get(inner_name)):
                    write_candidates.append({"orig": tc, "wt_name": inner_name})  
                    

            else:
                # Caso write directa (tool_select_*, tool_create_*, etc.)
                if name in allowed_names and is_write_tool(by_name.get(name)):
                    write_candidates.append({"orig": tc, "wt_name": name})

        if len(write_candidates) > 1:
            # Construimos llamadas sintéticas para alimentar pick_write_call
            synthetic_calls: List[Dict[str, Any]] = [
                {"name": c["wt_name"], "args": (c["orig"].get("args") or {})}
                for c in write_candidates
            ]
            best = pick_write_call(
                write_calls=synthetic_calls,
                flags=new_flags,
                tools_meta=tools_meta,
            )
            if best is not None:
                best_wt_name = best.get("name")
                # Buscar el candidate cuyo wt_name coincide
                best_candidate = next(
                    (c for c in write_candidates if c["wt_name"] == best_wt_name),
                    None,
                )
                if best_candidate is not None:
                    keep_call = best_candidate["orig"]
                    logger.info(
                        "%s [TOOLS PRIORITY] múltiples writes %s, se prioriza %s",
                        log_prefix,
                        [c["wt_name"] for c in write_candidates],
                        best_wt_name,
                    )
                    new_filtered: List[Dict[str, Any]] = []
                    for tc in filtered_by_name:
                        if tc is keep_call:
                            new_filtered.append(tc)
                        elif any(c["orig"] is tc for c in write_candidates):
                            # Este tc era una write candidata y NO es la elegida → la ignoramos
                            if tc.get("name") == "apply_write_tool":
                                a = tc.get("args") or {}
                                ignored_name = (a.get("tool") or tc.get("name"))
                                ignored_args = a.get("args") or {}
                            else:
                                ignored_name = tc.get("name")
                                ignored_args = tc.get("args") or {}
                            ignored_writes.append(
                                {"tool": ignored_name, "args": canon(ignored_args)}
                            )
                            deprioritized_tools.append(ignored_name)
                            logger.info(
                                "%s [TOOLS PRIORITY] WRITE ignorada por política 1-por-turno: %s",
                                log_prefix,
                                ignored_name,
                            )
                        else:
                            # No es write candidata: se mantiene tal cual
                            new_filtered.append(tc)
                    filtered_by_name = new_filtered
        # TOOLS PRIORITY - END

        # Si Nos quedamos sin llamadas permitidas, cortamos el bucle:
        # limpiamos histórico de sistema y metemos mensaje de supervisor.

        if not filtered_by_name:
            logger.info(f"{log_prefix}: Sin tool_calls permitidas tras filtrado; preparando mensaje de supervisor.")
            # Solo añadimos mensaje si hay texto humano útil
            delta: Dict[str, Any] = {}

            # Hint / mensaje base para el supervisor (usa get_hint si el LLM lo ha pedido)
            hint = build_hint_or_disallowed_message(ai, state, gen_int, gen_obj)
            
            

            # Nombres únicos de tools bloqueadas y despriorizadas
            blocked_names = sorted(set(blocked_tools or []))
            deprio_names = sorted(
                {w["tool"] for w in (ignored_writes or []) if w.get("tool")}
            )
            supervisor_text = build_supervisor_message(
                blocked_names,
                deprio_names,
                hint,
            )

            # Si había texto "humano" útil en la respuesta, lo preservamos sin tool_calls
            if _has_human_text(ai.content):
                kw = dict(ai.additional_kwargs or {})
                kw.pop("tool_calls", None)
                new_ai = AIMessage(
                    content=ai.content,              
                    additional_kwargs=kw,           
                    response_metadata=getattr(ai, "response_metadata", None),
                    id=getattr(ai, "id", None),
                    tool_calls=[],                   # explícito, pero podría omitirse
                )
                messages.append(new_ai)
                
            # Siempre añadimos el mensaje de supervisor
            messages: List[BaseMessage] = [
            # Señal al reducer para limpiar mensajes previos
            SystemMessage(
                    content="__CLEAN_AND_ADD__",
                    additional_kwargs={CLEAN_AND_ADD_KEY: CLEAN_AND_ADD_VAL},
            ),
                # Mensaje real de supervisor que verá el LLM
            SystemMessage(content=supervisor_text),
            ]
            logger.info(f"{log_prefix}: Mensaje de supervisor construido: {supervisor_text}",extra={"pretty":True})     
            new_refs["runtime_message"] = supervisor_text
            delta["messages"] =  messages
            
            if pending_info is not None:
                delta["pending_info"] = pending_info
            if new_refs != state.get("refs"):
                delta["refs"] = new_refs
            if new_flags != state.get("flags"):
                delta["flags"] = new_flags
            return delta

        # Si si que hay tools filtradas por nombre, NOS queda tratar los apply_write_tools para anticipar su estado       

        if pending.get("stage") in {"confirm_asked", "cancel_asked", "collecting" }:
            write_seen = True

        gated: List[Dict] = []
        gated_count = 0

        for call in filtered_by_name:
            name = call.get("name")
            raw_args = call.get("args", {}) or {}
            tool = by_name.get(name)
            if tool is None:
                continue

            if not is_write_tool(tool):
                if name == "apply_write_tool":
                    

                    if call["args"].get("tool") in allowed_names:
                        result,pending_info = _process_apply_write_tool(pending, call, state, message)
                        logger.info(f"{log_prefix}: Processed CONFIRM TOOL result:{result} pending_info:{pending_info}",extra={"pretty":True})
                    
                        if result:
                            if call["args"].get("tool") =="get_hint":
                                args_inner = call["args"].get("args") or {}
                                intent = args_inner.get("intent")
                                obj = args_inner.get("object")
                                if intent and obj:
                                    main_flow = f"{intent}:{obj}"
                            else:
                                write_seen = True
                                gated.append(result)
                                gated_count += 1

                    else:
                        # Tool interna no permitida → la marcamos como bloqueada
                        blocked_tools.append(call["args"].get("tool"))
                        # Forzamos llamada a get_hint 
                        gen_int, gen_obj = extract_intent_object(call["args"].get("why") or [])
                        logger.info(f"{log_prefix}: CONFIRM TOOL con tool no permitida: {call['args'].get('tool')}")
                else:
                    if pending.get("stage"):
                        logger.info(f"{log_prefix}: READ ignorada por política 1-por-turno: {name}")
                    else:
                        if call.get("name") in allowed_names and gated_count == 0:
                            gated.append(call)
                            gated_count += 1
                continue

            if write_seen or gated_count > 0:
                ignored_writes.append({"tool": name, "args": canon(raw_args)})
                deprioritized_tools.append(name)
                logger.info(f"{log_prefix}: WRITE ignorada por política 1-por-turno: {name}")
                continue

            write_seen = True
            reason = _extract_why(call.get("args"))
            stage_pending = pending.get("stage") if pending.get("tool") == name else ""
            res, ask_spec = _get_new_decission(name, raw_args,call, state, call.get("id"),reason,"",stage_pending)
            if res:
                logger.info(f"{log_prefix}: TOOL WRITE guiada: {name} con args={raw_args}")
                gated.append(res)
                gated_count += 1

        # [WHY-FIX] revise forzado conserva why
        if pending.get("stage") in {"ask_confirm", "collecting", "confirm_asked"} and gated_count == 0:
            reason = _extract_why(pending.get("args"))
            call = {
                "id": pending.get("id"),
                "name": "apply_write_tool",
                "args": {
                    "decision": "revise",
                    "tool": pending.get("tool"),
                    "args": pending.get("args"),
                    "message": "",
                    **({"why": reason} if reason else {}),
                },
            }
            result,pending_info = _process_apply_write_tool(pending, call, state,"")
            if result:
                write_seen = True
                gated.append(result)
                gated_count += 1

        filtered_changed = (filtered_by_name != tcalls) or bool(ignored_writes or blocked_tools)
        changed_calls = filtered_changed or (len(gated) != len(filtered_by_name)) or any(
            a.get("name") != b.get("name") or canon(a.get("args")) != canon(b.get("args"))
            for a, b in zip(gated, filtered_by_name)
        )

        #Si todo está bien y no hay cambios, no tocamos nada
        if not changed_calls:
            delta: Dict[str, Any] = {"messages": []}

            if pending_info is not None:
                logger.info(f"{log_prefix}: Setting pending_info to : {pending_info}",extra={"pretty":True})        
                delta["pending_info"] = pending_info

            if new_refs != state.get("refs"):
                delta["refs"] = new_refs
            if new_flags != state.get("flags"):
                delta["flags"] = new_flags
            
            logger.info(f"{log_prefix}: Setting delta to : {delta}",extra={"pretty":True})        

            return delta
        
        ## Pero si hemos toqueteado las tool calls, GRAN HERMANO II : 
        if gated_count > 0:
            hint = ""
            new_refs["runtime_message"] = ""
        else:
            hint = build_hint_or_disallowed_message(ai, state, gen_int, gen_obj)
            new_refs["runtime_message"] = hint

        kw = dict(ai.additional_kwargs or {})
        kw.pop("tool_calls", None)
        new_ai = AIMessage(
            content="",  # ai.content,
            additional_kwargs=kw,
            response_metadata=getattr(ai, "response_metadata", None),
            id=getattr(ai, "id", None),
            tool_calls=gated,
        )
        
        # Mensajes base: limpiador + AIMessage (se añaden más abajo)
        messages: List[BaseMessage] = [
            SystemMessage(
                content="__CLEAN_AND_ADD__",
                additional_kwargs={CLEAN_AND_ADD_KEY: CLEAN_AND_ADD_VAL},
            )
        ]

        if main_flow != "determinar:procedimiento": 
            logger.info("%s:MAIN_FLOW:%s,%s",log_prefix,main_flow,(state.get("refs") or {}).get("main_flow") or "")
            new_refs["main_flow_candidate"] = main_flow
        
            # Si después de strip/gating no queda ninguna tool a ejecutar,
            # construimos el supervisor para cortar el bucle.
            if gated_count == 0:
                blocked_names = sorted(
                {tc.get("name") for tc in disallowed_by_name if tc.get("name")}
                )
                deprio_names = sorted(
                    {w["tool"] for w in (ignored_writes or []) if w.get("tool")}
                )
                if blocked_names or deprio_names or hint:
                    supervisor_text = build_supervisor_message(
                    blocked_names,
                    deprio_names,
                    hint or GENERIC_DISALLOWED_MSG,
                    )
                    messages.append(SystemMessage(content=supervisor_text))

        messages.append(new_ai)

        delta: Dict[str, Any] = {"messages": messages}
        if new_refs != state.get("refs"):
            delta["refs"] = new_refs
        if new_flags != state.get("flags"):
            delta["flags"] = new_flags
        
        if pending_info is not None:
            logger.info(f"{log_prefix}: Setting pending_info to : {pending_info}",extra={"pretty":True})        
            delta["pending_info"] = pending_info
        
        logger.info(f"{log_prefix}: Setting delta to : {delta}",extra={"pretty":True})        

        return delta

    return _node
