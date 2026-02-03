from typing import List,Dict,Callable,Any,List, Sequence, Tuple, Mapping

from langchain_core.messages import AIMessage,HumanMessage,BaseMessage,SystemMessage,ToolMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from app.graph.utils.prompt_viewer import render_prompt_for_logging
from app.graph.state.state_types import LGState
from app.services.llm import llm,llm_summarizer
from app.services.llm_usage_collector import UsageTokenCollector
from app.graph.utils.gran_hermano import (
    GranHermanoIssue,
    detectar_problema_gran_hermano,
    construir_prompt_gran_hermano,
    crear_help_request_por_error,
)
from typing import List,Optional
from app.graph.make_tools import get_tool_by_name, is_confirmed
from app.core.container import get_workflow_service
from app.graph.nodes.post_tools_update_node import _unconfirm_acceptance_tool
import re




MAX_GRAN_HERMANO_ATTEMPTS = 3

PENDING_ACTION_APPLY = "apply_pending"
PENDING_ACTION_CONTINUE = "continue"

TASK_CONTEXT_MARKER = "<<<TASK_CONTEXT_START:"

from app.core.enums.prompt_patterns import (
    PatronEnum,
    AgenteEnum,
    BloqueEnum,
    PATRON_AGENTES,
    AGENTE_BLOQUES,
    AGENTE_SLOTS
)
import json,logging,time


from app.graph.utils.messages import normalize_ai_message

from app.graph.utils.llm_ctx import build_llm_ctx
from pydantic import BaseModel
from app.graph.utils.confirm_flow import   is_write_tool
from app.utils.logger import logger, set_trace_id
from app.graph.utils.prompt_vars   import  build_prompt_vars
from uuid import uuid4
from app.services.servicio_catalog_readable import (
    build_llm_catalog_readable,
    build_llm_catalog_pricing_params2,
    catalogo_pricing_cache_key,
) 
from app.services.cache_service import CacheCentral  
from pprint import pprint
from app.graph.state.pending_info_helpers import update_pending_info_delta
from app.core.settings_from_db import SettingsFromDB
from app.core.enums.empresa_functions import EmpresaFunctionalityEnum
from openai import BadRequestError

def _extract_json_obj(text: str) -> Dict[str, Any]:
    try:
        return json.loads(text)
    except Exception:
        pass
    try:
        m = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if m:
            return json.loads(m.group(0))
    except Exception:
        pass
    return {}

def _pending_mini_eval(
    state: LGState,
    llm_ctx: Dict[str, Any],
    history_since_cut: List[Dict[str, Any]],
    pending_args: Dict[str, Any],
    ask_spec: Optional[str],
    last_user_message: str,
) -> Dict[str, Any]:
    user_ctx = (state.get("refs") or {}).get("user_ctx") or {}
    payload = {
        "last_user_message": last_user_message,
        "main_flow": llm_ctx.get("main_flow"),
        "main_flow_candidate": llm_ctx.get("main_flow_candidate"),
        "pending_info": llm_ctx.get("pending_info"),
        "pending_args": pending_args or {},
        "ask_spec": ask_spec or "",
        "views": llm_ctx.get("views") or {},
        "saludo_flag": llm_ctx.get("saludo"),
        "language": llm_ctx.get("uil") or state.get("lang") or "es",
        "user_name": user_ctx.get("nombre") or "",
        "history_since_cut": history_since_cut,
    }

    prompt = (
        "Eres un clasificador de conversaciones. Devuelve SOLO un JSON válido con estas claves:\n"
        'cancel_intent (true/false), answer ("yes"|"no"|"other"), saludo (string), '
        'cancel_confirm_msg (string), not_accept_msg (string), updated_args (object), has_updates (true/false).\n'
        "Reglas:\n"
        "- Usa SOLO last_user_message para decidir cancel_intent y answer.\n"
        "- Si saludo_flag==0, saludo debe ser cadena vacía.\n"
        "- Si saludo_flag es 1 o 2, saludo debe ser breve y en el idioma indicado. "
        'Si hay user_name, usa "Saludos <nombre>." cuando el idioma sea español.\n'
        "- cancel_confirm_msg: una sola frase pidiendo confirmación de cancelación, SIN saludo.\n"
        "- not_accept_msg: una sola frase indicando no aceptación por ahora, SIN saludo.\n"
        "- updated_args: completa SOLO campos faltantes en pending_args usando history_since_cut y views.\n"
        "- No cambies campos ya completos en pending_args.\n"
        "- No inventes datos ni uses información previa al corte.\n"
        "- No añadas claves nuevas que no existan en pending_args o en ask_spec.\n"
        "- has_updates: true si updated_args añade o cambia cualquier valor respecto a pending_args; false en caso contrario.\n"
        "- No uses markdown ni texto extra fuera del JSON.\n"
        f"Contexto JSON:\n{json.dumps(payload, ensure_ascii=False)}"
    )

    try:
        mini_resp = (llm_summarizer or llm).invoke(prompt)
        content = getattr(mini_resp, "content", "") or ""
        data = _extract_json_obj(content)
    except Exception:
        data = {}

    return {
        "cancel_intent": bool(data.get("cancel_intent")),
        "answer": (data.get("answer") or "other"),
        "saludo": (data.get("saludo") or ""),
        "cancel_confirm_msg": (data.get("cancel_confirm_msg") or "¿Confirmas que deseas cancelar la operación en curso?"),
        "not_accept_msg": (data.get("not_accept_msg") or "Entiendo, por ahora no aceptaré la operación."),
        "updated_args": data.get("updated_args") or {},
        "has_updates": bool(data.get("has_updates")),
    }

def _history_since_cut(
    state: LGState,
    max_msgs: int = 30,
    max_chars: int = 5000,
) -> List[Dict[str, Any]]:
    msgs: List[BaseMessage] = list(state.get("messages") or [])
    start_idx = 0
    for i in range(len(msgs) - 1, -1, -1):
        m = msgs[i]
        if isinstance(m, SystemMessage):
            content = getattr(m, "content", "") or ""
            if isinstance(content, str) and TASK_CONTEXT_MARKER in content:
                start_idx = i + 1
                break
    collected: List[Dict[str, Any]] = []
    for m in msgs[start_idx:]:
        role = None
        name = None
        if isinstance(m, HumanMessage):
            role = "user"
        elif isinstance(m, AIMessage):
            role = "assistant"
        elif isinstance(m, ToolMessage):
            role = "tool"
            name = getattr(m, "name", None) or (getattr(m, "additional_kwargs", {}) or {}).get("name")
        elif isinstance(m, SystemMessage):
            role = "system"
        if not role:
            continue
        content = _content_get_text(getattr(m, "content", "")) or ""
        content = content.strip()
        if not content:
            continue
        if len(content) > 800:
            content = content[:800] + "…"
        entry: Dict[str, Any] = {"role": role, "content": content}
        if name:
            entry["name"] = name
        collected.append(entry)
    if len(collected) > max_msgs:
        collected = collected[-max_msgs:]
    if max_chars and max_chars > 0:
        trimmed: List[Dict[str, Any]] = []
        total = 0
        for item in reversed(collected):
            size = len(item.get("content", ""))
            if total + size > max_chars:
                continue
            trimmed.append(item)
            total += size
        collected = list(reversed(trimmed))
    return collected

def _last_user_message_from_history(history: List[Dict[str, Any]]) -> str:
    for item in reversed(history):
        if item.get("role") == "user":
            return str(item.get("content") or "").strip()
    return ""

def _has_task_context_marker(state: LGState) -> bool:
    for m in (state.get("messages") or []):
        if isinstance(m, SystemMessage):
            content = getattr(m, "content", "") or ""
            if isinstance(content, str) and TASK_CONTEXT_MARKER in content:
                return True
    return False

def _apply_updated_args(
    pending_args: Dict[str, Any],
    candidate: Any,
    ask_spec: Optional[str],
) -> Dict[str, Any]:
    updated = dict(pending_args or {})
    allowed_new_keys = set(updated.keys())
    if isinstance(ask_spec, str) and ask_spec.strip():
        for line in ask_spec.splitlines():
            m = re.match(r"\\s*([A-Za-z0-9_.-]+)\\s*:", line)
            if m:
                allowed_new_keys.add(m.group(1))
        # También recoge claves declaradas como campo=foo.bar en el ask_spec
        for m in re.finditer(r"campo=([A-Za-z0-9_.-]+)", ask_spec):
            allowed_new_keys.add(m.group(1))

    def _set_dotted_key(d: Dict[str, Any], dotted: str, value: Any) -> None:
        """Escribe value en un dict anidado siguiendo notación con puntos."""
        parts = dotted.split(".")
        if not parts:
            return
        cur = d
        for p in parts[:-1]:
            if p not in cur or not isinstance(cur[p], dict):
                cur[p] = {}
            cur = cur[p]
        cur[parts[-1]] = value

    if isinstance(candidate, dict):
        for k, v in candidate.items():
            if k in updated:
                if _is_missing(updated.get(k)) and not _is_missing(v):
                    updated[k] = v
                continue
            if k in allowed_new_keys and not _is_missing(v):
                if "." in k:
                    _set_dotted_key(updated, k, v)
                else:
                    updated[k] = v
    return updated

def _log_pending_action(
    *,
    case_id: str,
    stage: str,
    tool: str,
    decision: str,
    main_flow: str,
    main_flow_candidate: str,
    last_user_message: str,
    cut_marker_present: bool,
    args: Dict[str, Any],
    ask_spec: Optional[str],
    has_updates: bool,
) -> None:
    try:
        info = {
            "case": case_id,
            "stage": stage,
            "tool": tool,
            "decision": decision,
            "main_flow": main_flow,
            "main_flow_candidate": main_flow_candidate,
            "cut_marker_present": cut_marker_present,
            "last_user_message": last_user_message,
            "args_keys": list((args or {}).keys()),
            "ask_spec": ask_spec or "",
            "has_updates": has_updates,
        }
        logger.info("PENDING_ACTION: %s", info, extra={"pretty": True, "topic": "pending_action"})
    except Exception:
        logger.info("PENDING_ACTION: case=%s decision=%s tool=%s", case_id, decision, tool)

def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ""
    if isinstance(value, (list, dict)):
        return len(value) == 0
    return False

def _concat_saludo(saludo: str, message: str) -> str:
    if saludo:
        return f"{saludo}{message}"
    return message

def _build_apply_write_call(
    *,
    decision: str,
    tool: str,
    args: Dict[str, Any],
    why: Optional[str],
    message: Optional[str] = None,
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "decision": decision,
        "tool": tool,
        "args": args or {},
    }
    if why:
        payload["why"] = why
    if message:
        payload["message"] = message
    return {
        "id": f"tc_{uuid4().hex}",
        "name": "apply_write_tool",
        "args": payload,
    }

def handle_pending_info(state: LGState) -> tuple[Optional[AIMessage], str]:
    """
    Gestiona pending_info antes del flujo normal del LLM.
    Devuelve:
      - ai_message: respuesta calculada (si aplica)
      - action: "apply_pending" o "continue"
    """
    pending = state.get("pending_info")
    if not pending:
        return None, PENDING_ACTION_CONTINUE
    if not isinstance(pending, dict):
        return None, PENDING_ACTION_CONTINUE

    llm_ctx = build_llm_ctx(state, skip_user=False)
    llm_ctx_local = dict(llm_ctx)
    if _has_task_context_marker(state):
        recent_history = _history_since_cut(state)
        llm_ctx_local["last_user_message"] = _last_user_message_from_history(recent_history)
    pending_ctx = llm_ctx_local.get("pending_info") or {}
    tool = pending.get("tool")
    args = pending.get("args") if isinstance(pending.get("args"), dict) else {}
    ask_spec = pending.get("ask_spec") or pending_ctx.get("ask_spec")
    why = pending.get("why")
    stage = pending.get("stage") or pending_ctx.get("stage")

    if not tool:
        return None, PENDING_ACTION_CONTINUE

    main_flow = (llm_ctx_local.get("main_flow") or "").strip()
    main_flow_candidate = (llm_ctx_local.get("main_flow_candidate") or "").strip()
    history_since_cut = _history_since_cut(state)
    last_user_message = _last_user_message_from_history(history_since_cut)
    cut_marker_present = _has_task_context_marker(state)
    mini_eval = _pending_mini_eval(
        state,
        llm_ctx_local,
        history_since_cut,
        args,
        ask_spec,
        last_user_message,
    )
    saludo = mini_eval.get("saludo") or ""
    updated_args_from_model = _apply_updated_args(args, mini_eval.get("updated_args"), ask_spec)
    has_updates = bool(mini_eval.get("has_updates")) or (updated_args_from_model != (args or {}))

    # A) Cancelación explícita del usuario
    if mini_eval.get("cancel_intent"):
        msg = _concat_saludo(saludo, mini_eval.get("cancel_confirm_msg") or "")
        call = _build_apply_write_call(
            decision="ask_cancel",
            tool=tool,
            args=args,
            why=why,
            message=msg,
        )
        _log_pending_action(
            case_id="A",
            stage=str(stage),
            tool=tool,
            decision="ask_cancel",
            main_flow=main_flow,
            main_flow_candidate=main_flow_candidate,
            last_user_message=last_user_message,
            cut_marker_present=cut_marker_present,
            args=args,
            ask_spec=ask_spec,
            has_updates=has_updates,
        )
        return AIMessage(content="", tool_calls=[call]), PENDING_ACTION_APPLY

    # B) Cambio de procedimiento pendiente
    if main_flow == "determinar:procedimiento" and main_flow != main_flow_candidate:
        msg = _concat_saludo(saludo, mini_eval.get("cancel_confirm_msg") or "")
        call = _build_apply_write_call(
            decision="ask_cancel",
            tool=tool,
            args=args,
            why=why,
            message=msg,
        )
        _log_pending_action(
            case_id="B",
            stage=str(stage),
            tool=tool,
            decision="ask_cancel",
            main_flow=main_flow,
            main_flow_candidate=main_flow_candidate,
            last_user_message=last_user_message,
            cut_marker_present=cut_marker_present,
            args=args,
            ask_spec=ask_spec,
            has_updates=has_updates,
        )
        return AIMessage(content="", tool_calls=[call]), PENDING_ACTION_APPLY

    # C) pending_info.stage == "collecting"
    if stage == "collecting":
        updated_args = updated_args_from_model
        call = _build_apply_write_call(
            decision="revise",
            tool=tool,
            args=updated_args,
            why=why,
        )
        _log_pending_action(
            case_id="C",
            stage=str(stage),
            tool=tool,
            decision="revise",
            main_flow=main_flow,
            main_flow_candidate=main_flow_candidate,
            last_user_message=last_user_message,
            cut_marker_present=cut_marker_present,
            args=updated_args,
            ask_spec=ask_spec,
            has_updates=has_updates,
        )
        return AIMessage(content="", tool_calls=[call]), PENDING_ACTION_APPLY

    # D) pending_info.stage == "confirm_asked"
    if stage == "confirm_asked":
        decision = mini_eval.get("answer") or "other"
        if has_updates:
            updated_args = updated_args_from_model
            call = _build_apply_write_call(
                decision="ask_confirm",
                tool=tool,
                args=updated_args,
                why=why,
            )
        elif decision == "yes":
            call = _build_apply_write_call(
                decision="yes",
                tool=tool,
                args=args,
                why=why,
            )
        elif decision == "no":
            call = _build_apply_write_call(
                decision="no",
                tool=tool,
                args=args,
                why=why,
            )
        else:
            updated_args = updated_args_from_model
            call = _build_apply_write_call(
                decision="ask_confirm",
                tool=tool,
                args=updated_args,
                why=why,
            )
        _log_pending_action(
            case_id="D",
            stage=str(stage),
            tool=tool,
            decision=call["args"]["decision"],
            main_flow=main_flow,
            main_flow_candidate=main_flow_candidate,
            last_user_message=last_user_message,
            cut_marker_present=cut_marker_present,
            args=call["args"].get("args") or {},
            ask_spec=ask_spec,
            has_updates=has_updates,
        )
        return AIMessage(content="", tool_calls=[call]), PENDING_ACTION_APPLY

    # E) pending_info.stage == "cancel_asked"
    if stage == "cancel_asked":
        decision = mini_eval.get("answer") or "other"
        if has_updates:
            updated_args = updated_args_from_model
            msg = _concat_saludo(saludo, mini_eval.get("cancel_confirm_msg") or "")
            call = _build_apply_write_call(
                decision="ask_cancel",
                tool=tool,
                args=updated_args,
                why=why,
                message=msg,
            )
        elif decision == "yes":
            call = _build_apply_write_call(
                decision="yes",
                tool=tool,
                args=args,
                why=why,
            )
        elif decision == "no":
            call = _build_apply_write_call(
                decision="no",
                tool=tool,
                args=args,
                why=why,
            )
        else:
            updated_args = updated_args_from_model
            msg = _concat_saludo(saludo, mini_eval.get("cancel_confirm_msg") or "")
            call = _build_apply_write_call(
                decision="ask_cancel",
                tool=tool,
                args=updated_args,
                why=why,
                message=msg,
            )
        _log_pending_action(
            case_id="E",
            stage=str(stage),
            tool=tool,
            decision=call["args"]["decision"],
            main_flow=main_flow,
            main_flow_candidate=main_flow_candidate,
            last_user_message=last_user_message,
            cut_marker_present=cut_marker_present,
            args=call["args"].get("args") or {},
            ask_spec=ask_spec,
            has_updates=has_updates,
        )
        return AIMessage(content="", tool_calls=[call]), PENDING_ACTION_APPLY

    # F) pending_info.stage == "confirm_acceptance"
    if stage == "confirm_acceptance":
        decision = mini_eval.get("answer") or "other"
        if has_updates:
            updated_args = updated_args_from_model
            msg = _concat_saludo(saludo, mini_eval.get("not_accept_msg") or "")
            call = _build_apply_write_call(
                decision="no",
                tool=tool,
                args=updated_args,
                why=why,
                message=msg,
            )
        elif decision == "yes":
            call = _build_apply_write_call(
                decision="yes",
                tool=tool,
                args=args,
                why=why,
            )
        elif decision == "no":
            call = _build_apply_write_call(
                decision="no",
                tool=tool,
                args=args,
                why=why,
            )
        else:
            updated_args = updated_args_from_model
            msg = _concat_saludo(saludo, mini_eval.get("not_accept_msg") or "")
            call = _build_apply_write_call(
                decision="no",
                tool=tool,
                args=updated_args,
                why=why,
                message=msg,
            )
        _log_pending_action(
            case_id="F",
            stage=str(stage),
            tool=tool,
            decision=call["args"]["decision"],
            main_flow=main_flow,
            main_flow_candidate=main_flow_candidate,
            last_user_message=last_user_message,
            cut_marker_present=cut_marker_present,
            args=call["args"].get("args") or {},
            ask_spec=ask_spec,
            has_updates=has_updates,
        )
        return AIMessage(content="", tool_calls=[call]), PENDING_ACTION_APPLY

    return None, PENDING_ACTION_CONTINUE


def _log_full_prompt(log_prefix: str, trace_id: str, prompt_messages: Sequence[BaseMessage]) -> None:
    try:
        full_prompt_text = render_prompt_for_logging(prompt_messages, hidden_tags=set())
        logger.info(
            "%s PROMPT COMPLETO trace_id=%s\n%s",
            log_prefix,
            trace_id,
            full_prompt_text,
            extra={"force_multiline": True, "prompt_log": True, "trace_id": trace_id},
        )
    except Exception:
        logger.exception("%s: error loggeando prompt completo", log_prefix)

def next_step_for_llm(procedure: str, state_flags: list[str]) -> str | None:
    svc = get_workflow_service()
    return svc.get_next_step(procedure, state_flags)


def _eval_policies(policies: list[list[str]] | None, flags: list[str] | None) -> tuple[bool, list[list[str]]]:
    """DNF: es obligatoria si existe una sublista cuyos flags ⊆ flags actuales."""
    flags = set(flags or [])
    lines = [set(l) for l in (policies or []) if l]
    if not lines:  # sin policies => no restringe
        return False, []
    matched = [list(line) for line in lines if line.issubset(flags)]
    return (len(matched) > 0), matched
 
 
def _coerce_policies(raw: Any) -> List[List[str]]:
    """
    Normaliza 'policies' a List[List[str]].
    Acepta:
      - [["rule1", "rule2"], ["ruleA"]]
      - ["rule1", "rule2"]           -> [["rule1"], ["rule2"]]
      - "rule1"                      -> [["rule1"]]
      - listas mixtas; filtra no-str.
    """
    if raw is None:
        return []
    # str -> [[str]]
    if isinstance(raw, str):
        return [[raw]]
    if isinstance(raw, list):
        out: List[List[str]] = []
        for item in raw:
            if item is None:
                continue
            if isinstance(item, str):
                out.append([item])  # cada str aislado es una policy-line
            elif isinstance(item, (list, tuple)):
                line = [x for x in item if isinstance(x, str)]
                if line:
                    out.append(line)
        return out
    # cualquier otra cosa -> vacío
    return []


def _compute_proc_llmpt(state: LGState,   main_flow: str) -> str:
    """
    Determina el proc_llmpt en función de pending_info y de la última tool ejecutada.
    """
    proc = (state.get("refs") or {}).get("llm_post_act")
    if  proc:
        return proc
    else:
        return "error"


def _filter_procedure_items_by_functions(text: str, enabled_funcs: set[str]) -> str:
    """
    Filtra bloques marcados con [func] ... [/func] según funciones habilitadas.
    También soporta marcadores inline [func] en la misma línea.
    Solo reconoce tags que coincidan con EmpresaFunctionalityEnum.value.
    """
    if not text or not enabled_funcs:
        return text
    all_funcs = {f.value.lower() for f in EmpresaFunctionalityEnum}
    enabled_lower = {f.lower() for f in enabled_funcs}
    tag_re = re.compile(r"\[/?([A-Za-z0-9_.:-]+)\]")

    include_stack: List[bool] = [True]
    out_lines: List[str] = []

    for line in text.splitlines():
        segments: List[str] = []
        pos = 0
        for m in tag_re.finditer(line):
            tag = m.group(0)
            name = (m.group(1) or "").lower()
            is_close = tag.startswith("[/")

            if include_stack[-1]:
                segments.append(line[pos:m.start()])

            if name in all_funcs:
                if is_close:
                    if len(include_stack) > 1:
                        include_stack.pop()
                else:
                    include_stack.append(name in enabled_lower)

            pos = m.end()

        if include_stack[-1]:
            segments.append(line[pos:])

        combined = "".join(segments)
        if include_stack[-1]:
            out_lines.append(combined)

    return "\n".join(out_lines)

   


# --------------------------------------------------------------------------- #
# Helper: describir esquemas Pydantic (soporta anidación y $ref)             #
# --------------------------------------------------------------------------- #
def _describe_schema_fields(schema_model: BaseModel) -> Dict[str, Any]:
    """
    Genera una descripción jerárquica:
    - Recorre propiedades anidadas y arrays.
    - Resuelve $ref usando $defs del schema.
    - Evita bucles mediante lista de refs vistas.
    - Devuelve fields con children (no aplanado).
    """
    try:
        schema = schema_model.model_json_schema(ref_template="#/$defs/{model}")
    except Exception:
        return {"fields": []}

    defs = schema.get("$defs", {}) or {}
    root_props = schema.get("properties", {}) or {}
    root_required = set(schema.get("required", []) or [])

    def resolve_ref(node: Dict[str, Any]) -> Dict[str, Any]:
        ref = node.get("$ref")
        if not ref:
            return node
        ref_name = ref.split("/")[-1]
        return defs.get(ref_name, {})

    def walk(name: str, node: Dict[str, Any], required_set: set, seen: set):
        node = resolve_ref(node)
        ntype = node.get("type")
        desc = node.get("description") or ""

        field: Dict[str, Any] = {
            "name": name,
            "type": ntype or "any",
            "required": name in required_set,
            "description": desc,
        }

        ref_id = node.get("$ref") or node.get("title")
        if ref_id:
            if ref_id in seen:
                field["description"] = desc or "(recursivo)"
                return field
            seen = set(seen)
            seen.add(ref_id)

        if ntype == "object":
            child_props = node.get("properties", {}) or {}
            child_req = set(node.get("required", []) or [])
            children = [
                walk(child_name, child_node, child_req, seen)
                for child_name, child_node in child_props.items()
            ]
            children = [c for c in children if c]
            if children:
                field["children"] = children
        elif ntype == "array":
            items = node.get("items") or {}
            child = walk("[]", items, set(), seen)
            if child:
                field["children"] = [child]

        return field

    fields: List[Dict[str, Any]] = []
    for prop_name, prop_node in root_props.items():
        f = walk(prop_name, prop_node, root_required, set())
        if f:
            fields.append(f)

    return {"fields": fields}

from langchain_core.messages import HumanMessage, BaseMessage
from typing import List

#Helper para extraer el último mensaje humano

def last_human_text(msgs: List[BaseMessage]) -> str:
    if not msgs:
        return ""
    # caso común: el último es humano
    m = msgs[-1]
    if isinstance(m, HumanMessage):
        return m.content or ""
    # si no, busca en reversa sin mutar la lista
    for m in reversed(msgs):
        if isinstance(m, HumanMessage):
            return m.content or ""
    return ""



def _intent_object_for_tool(name: str, tools: List[Any]) -> Optional[str]:
    """Devuelve intent_object del catálogo de tools por nombre."""
            
    for t in tools or []:
        if getattr(t, "name", "") == name:
            meta = getattr(t, "metadata", {}) or {}
            io = meta.get("intent_object")
            if isinstance(io, str):
                return io.strip()
    return None


def skip_user_turn(state,  write_tools: List[Any]) -> bool:
    
    
    val = state.get("refs",{}).get("skip_user_turn",False)


    # Sin sufijo: evaluar por intent_object de la última tool
    
    ltd = state.get("meta", {}).get("last_tool", {})
    ltdn =  (ltd.get("last_tool_name") or "")
    if ltdn == "apply_write_tool":
       ltdn = (state.get("pending_info") or {}).get("tool") or ""

    ltds =  (ltd.get("last_tool_status") or "")
    intent_obj= _intent_object_for_tool(ltdn, write_tools) or ""
    if val:
        logger.info( f"LLM pidió salto de turno anterior")
    else:
        logger.info( f"LLM NO pidió salto de turno en turno anterior")
    
    return val

 
def build_write_tool_catalog(allowed_tools,flags) -> str:
    catalog = []
    count =  0
    for t in allowed_tools:
       
        meta = getattr(t, "metadata", {}) or {}
        is_write = is_write_tool(t)
        if not is_write:
            continue
        # intenta sacar schema Pydantic si existe
         #--- extrae y normaliza policies ---
        policies = _coerce_policies(meta.get("policies"))
        ok, _m = _eval_policies(policies, flags)
        schema = {}
        try:
            schema_model: BaseModel = getattr(t, "args_schema", None)
            # Permite que el schema exponga una versión más descriptiva para catálogo
            catalog_schema = getattr(schema_model, "__catalog_schema__", None)
            use_schema = catalog_schema or schema_model
            if use_schema and hasattr(use_schema, "model_json_schema"):
                schema = _describe_schema_fields(use_schema)
        except Exception:
            pass

        # --- intent_object desde metadata (si existe) ---
        intent_object = meta.get("intent_object")
        if isinstance(intent_object, str):
            intent_object = intent_object.strip()
        else:
            intent_object = None
 
        entry = {
             "name": getattr(t, "name", ""),
             "purpose": getattr(t, "description", ""),
             'mandatory' : "True"if ok else "False",
             "schema": schema,}
        
        
        if intent_object:
            entry["intent_object"] = intent_object
        
        catalog.append(entry)
        count+=1
    # Devuelve JSON compacto que el LLM pueda “leer”
    return json.dumps({"write_tools_catalog": catalog}, ensure_ascii=False, indent=2),count 
 
 
def _render_context(ctx: dict) -> str:
    # Muestra solo lo útil
    subset = {}
    for k in ("timezone"):
        if k in ctx and ctx[k] is not None:
            subset[k] = ctx[k]
    if not subset:
        return "Contexto operativo: {}"
    return "Contexto operativo:\n" + json.dumps(subset, ensure_ascii=False)
 

import re
from copy import deepcopy
from typing import Any, Dict, List, Tuple
from langchain_core.messages import AIMessage

# Detecta "PETICIÓN DE CONFIRMACIÓN:" (tolerante con acentos y espacios)

CONFIRM_TAG_RE = re.compile(r"\bPETICI[ÓO]N\s+DE\s+CONFIRMACI[ÓO]N:\s*", re.IGNORECASE)

def _content_get_text(content: Any) -> str:
    """Extrae texto del content (string o lista de segmentos {'type':'text'})."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for seg in content:
            if isinstance(seg, dict) and seg.get("type") == "text":
                parts.append(seg.get("text", ""))
        return "\n".join(p for p in parts if p)
    return str(content)

def _content_set_text(original: Any, new_text: str) -> Any:
    """Sustituye el texto preservando segmentos no-text (p.ej. tool_calls)."""
    if isinstance(original, str):
        return new_text
    if isinstance(original, list):
        new = []
        replaced = False
        for seg in original:
            if not replaced and isinstance(seg, dict) and seg.get("type") == "text":
                new.append({"type": "text", "text": new_text})
                replaced = True
            else:
                new.append(seg)
        if not replaced:
            new.append({"type": "text", "text": new_text})
        return new
    return new_text


def sanitize_ai_msg_content_on_toolcall(ai_msg: Any) -> Any:
    """
    Invariante:
      - Si hay tool_calls => content debe quedar vacío (nunca mostrar JSON/texto del LLM).
    Compatible con mensajes tipo LangChain (AIMessage) u objetos similares.
    """
    tool_calls = getattr(ai_msg, "tool_calls", None) or []
    if not tool_calls:
        add = getattr(ai_msg, "additional_kwargs", None) or {}
        tool_calls = add.get("tool_calls") or []
    if tool_calls:
        ai_msg.content = _content_set_text(getattr(ai_msg, "content", ""), "")
    return ai_msg


def _strip_empty_tool_calls(messages: List[BaseMessage]) -> List[BaseMessage]:
    """Elimina tool_calls vacíos de mensajes antes de enviarlos al LLM (evita 400 empty_array)."""
    cleaned: List[BaseMessage] = []
    for m in messages:
        mc = deepcopy(m)
        try:
            tc = getattr(mc, "tool_calls", None)
            if tc == []:
                mc.tool_calls = None  # type: ignore[attr-defined]
        except Exception:
            pass
        try:
            kwargs = dict(getattr(mc, "additional_kwargs", {}) or {})
            if "tool_calls" in kwargs and (kwargs["tool_calls"] in (None, [], "")):
                kwargs.pop("tool_calls", None)
                mc.additional_kwargs = kwargs  # type: ignore[attr-defined]
        except Exception:
            pass
        cleaned.append(mc)
    return cleaned

def post_invoke_handle_confirmation(
    ai_msg: AIMessage, state: Dict[str, Any],log_prefix="LLM"
) -> Dict[str, Any] | None:
    """
    Si ai_msg contiene 'PETICIÓN DE CONFIRMACIÓN:', limpia el texto
    y actualiza state: pending_info.stage, flags (-needs_confirmation +decision_analisys).
    Devuelve (ai_msg_modificado, state_modificado).
    """
    text = _content_get_text(ai_msg.content) or ""
    
    if not CONFIRM_TAG_RE.search(text):
        # Nada que hacer
        return  None
    else:
        logger.info("%s: CONTENIDO A CONFIRMAR:%s",log_prefix,text)

    # 1) Limpia etiqueta del contenido
    cleaned_text = CONFIRM_TAG_RE.sub("", text, count=1).strip()
    ai_msg.content = _content_set_text(ai_msg.content, cleaned_text)
    logger.info("LLM pidió confirmación; limpiando texto y actualizando estado.")

    
    flags  = list(state.get("flags") or [])
    pending = state.get("pending_info", {}) or {}
    delta = None

    
    if pending:
        # 2) Actualiza flags
        flags = [f for f in (state.get("flags") or []) if f != "needs_confirmation"]
        if "decision_analisys" not in flags:
            flags.append("decision_analisys")

        # 3) Actualiza pending_info.stage
        confirm_mode = is_confirmed(pending.get("tool") or "")
        logger.info(f"{log_prefix}: Modo de confirmación detectado: {confirm_mode}")
        if confirm_mode == "Acceptance":
            delta = update_pending_info_delta(state, stage="confirm_acceptance")   
            flags = _unconfirm_acceptance_tool(flags,pending.get("tool"))
        else:
            delta = update_pending_info_delta(state, stage="confirm_asked")
        
    else:
        flags = None

    ret = {}
    if flags is not None:
        ret["flags"] = flags
    if delta is not None:
        ret["pending_info"] = delta 

    return ret or None
 


PROMPT_WITH_TOOLS = ChatPromptTemplate.from_messages([
    ("system",    "{system_core}"),
    ("system", "{tools_catalog_block}"),
    ("system", "{knowledge_block}"),
    ("system", "{llm_ctx_block}"),
    ("system", "{style_block}"),
    ("system", "{tactical_block}"),
    MessagesPlaceholder("messages"),
    ("system", "{runtime_guardrail_block}"),
    # 🔴 Render block (lo último que lee antes de escribir)
    ("system", "{render_block}"),
    ("system", "{reinforce_block}"),
    
])

PROMPT_POST = ChatPromptTemplate.from_messages([
    ("system",    "{system_core}"),
    ("system", "{tools_catalog_block}"),
    ("system", "{style_block}"),
    ("system", "{tactical_block}"),
    ("system",  "Usa este contexto para generar la respuesta final al usuario:\n\n{llm_ctx_block}"),  # táctica post-tools (si la tienes)
    MessagesPlaceholder("messages"),
   # ("system", "{runtime_guardrail_block}"),
    # 🔴 Render block (lo último que lee antes de escribir)
    ("system", "{render_block}"),
    ("system", "{reinforce_block}"),
               
])


from datetime import datetime
from zoneinfo import ZoneInfo
import pytz
from app.core.settings_from_db import SettingsFromDB

def _to_tz(timezone_str: str):
    try:
        return ZoneInfo(timezone_str)
    except Exception:
        try:
            return pytz.timezone(timezone_str)
        except Exception:
            return ZoneInfo("UTC")

def get_local_datetime_string(timezone_str: str) -> str:
    """
    Devuelve marca legible en la TZ indicada. Si es inválida, cae a UTC.
    """
    tz = _to_tz(timezone_str)
    local_dt = datetime.now(tz)
    return local_dt.strftime("%H:%M:%S del %A %d/%m/%Y")


def _timezone_from_state(state: LGState) -> str:
    """
    Obtiene la zona horaria de la empresa (cacheada) o del contexto; fallback UTC.
    """
    # 1) Intentar la TZ de empresa desde SettingsFromDB
    try:
        empresa_id = state.get("empresa_id")
        db = (state.get("runnable") or {}).get("db")
        if empresa_id and db:
            tz = SettingsFromDB.get_empresa_timezone(db, empresa_id)
            if tz:
                return tz
    except Exception:
        pass

    # 2) Intentar contexto explícito
    tz_ctx = (state.get("context") or {}).get("timezone") or (state.get("refs") or {}).get("timezone")
    if tz_ctx:
        return str(tz_ctx)

    return "UTC"

def _build_pending_result(
    *,
    state: LGState,
    ai_msg: AIMessage,
    allow_tools: bool,
    skip_user: bool,
    log_prefix: str,
) -> Dict[str, Any]:
    clean_msg = sanitize_ai_msg_content_on_toolcall(ai_msg)
    timezone_str = _timezone_from_state(state)
    tz_local = _to_tz(timezone_str)

    now_dt = datetime.now(tz_local)
    loc_time = now_dt.strftime("%H:%M:%S del %A %d/%m/%Y")
    loc_time_iso = now_dt.isoformat()

    new_refs: Dict[str, Any] = {
        "last_user_turn": loc_time,
        "last_user_turn_iso": loc_time_iso,
        "skip_user_turn": skip_user,
        "skip_llm_pt": False,
        "runtime_message": "",
    }

    if allow_tools:
        new_refs["skip_user_turn"] = False

    if skip_user and not allow_tools:
        sys_msg = SystemMessage(
            content=(
                "Continúa con el procedimiento si procede o ofrece ayuda en caso contrario, "
                "usa [BLOQUE: TACTICAL]."
            )
        )
        messages_out: List[BaseMessage] = [clean_msg, sys_msg]
    else:
        messages_out = [clean_msg]

    logger.info("%s: pending_info handled (action=apply_pending)", log_prefix)

    return {
        "messages": messages_out if not allow_tools else [clean_msg],
        "usage": {},
        "model_name": state.get("model_name"),
        "meta": {"last_node": "llm", "llm_tool_calls": getattr(ai_msg, "tool_calls", None)},
        "refs": new_refs,
        "lang": state.get("lang"),
    }


from pprint import pformat
import builtins
import inspect

def dump_llm_object(obj, depth: int = 2) -> str:
    """
    Devuelve un string legible con todos los atributos relevantes del LLM bindeado.
    Incluye _bound_tools, invocation params y el __dict__ completo.
    depth controla cuán profundo se inspeccionan objetos anidados.
    """
    out = {}
    # 1. Básicos
    out["type"] = type(obj).__name__
    out["repr"] = repr(obj)

    # 2. Invocation params (LangChain)
    try:
        out["invocation_params"] = obj._get_invocation_params({})
    except Exception as e:
        out["invocation_params_error"] = str(e)

    # 3. Tools bindeadas
    for attr in ("_bound_tools", "bound_tools"):
        if hasattr(obj, attr):
            try:
                out["bound_tools"] = getattr(obj, attr)
            except Exception as e:
                out["bound_tools_error"] = str(e)
            break

    # 4. Todos los atributos visibles (sin sombrear vars)
    try:
        out["__dict__"] = builtins.vars(obj)
    except Exception:
        try:
            out["__dict__"] = obj.__dict__
        except Exception:
            out["__dict__"] = "no accesible"

    # 5. Métodos y miembros si quieres ver TODO
    try:
        out["members"] = [n for n, _ in inspect.getmembers(obj)]
    except Exception:
        pass

    return pformat(out, depth=depth, width=160)

 
def llm_node_factory2(get_tools_from_state: Callable[[Dict[str, Any]], Any],allow_tools: bool = True) -> Callable[[LGState], dict]:
 
    def _llm_node(state: LGState) -> dict:

        db = state["runnable"]["db"]
        empresa_id = state["empresa_id"]
        log_prefix = "LLM:" if allow_tools else "LLM PT:"
        cache = CacheCentral
        current_trace_id = uuid4().hex
        set_trace_id(current_trace_id)

        pending_ai: Optional[AIMessage] = None
        pending_action = PENDING_ACTION_CONTINUE
        if allow_tools and state.get("pending_info") is not None:
            pending_ai, pending_action = handle_pending_info(state)

        # Catálogo de servicios cacheado para la empresa (solo pricing_params)
        empresa_cache_id = empresa_id or SettingsFromDB.get_nestor_empresa_id(db)
        cache_key = catalogo_pricing_cache_key(empresa_cache_id)
        prompt_servicios = cache.get_or_set(
            db=db,
            key=cache_key,
            compute_fn=lambda uid=empresa_cache_id: build_llm_catalog_pricing_params2(db, uid) if uid else "empresa anónimo",
            ttl=86400,  # Tiempo de vida en caché, opcional
            model=None  # Si no estás usando un modelo Pydantic, deja None
        )

        # CONSTRUYE CATÁLOGO DE HERRAMIENTAS

        tools, no_permitidas, obligadas = get_tools_from_state(state)
         
         # Normaliza lista de objetos tool (vals)
        if isinstance(tools, dict) and not all(isinstance(k, str) for k in tools):
            vals = list(tools.values())
        elif isinstance(tools, dict):  # dict con nombres -> objetos
            vals = [tools[k] for k in tools.keys()]
        else:
            vals = list(tools or [])
        
        flags = state.get("flags") or []
        nombres = [getattr(t, 'name', None) or getattr(t, '__name__', None) or type(t).__name__ for t in vals] if not (isinstance(tools, dict) and all(isinstance(k, str) for k in tools)) else list(vals)
        
        
        # 1) SOLO exponer tools “invocables” al LLM (READ/SYSTEM). Excluye WRITE.
        
        tools_for_llm = [] # Tools que se pasan al LLM 
        write_tools = []
        for t in vals:
            meta = getattr(t, "metadata", {}) or {}
            name = getattr(t, "name", "") or type(t).__name__
            tags = getattr(t, "tags", []) or []
            is_write =is_write_tool(t)
            if (not is_write) :
                tools_for_llm.append(t)
            if is_write:
                write_tools.append(t)
        

        nombres_wt = [getattr(t, 'name', None) or getattr(t, '__name__', None) or type(t).__name__ for t in write_tools]
          
        #Obtiene si la últiama tool pidió saltar turno usuario
        skip_user = skip_user_turn(state, write_tools)

        if allow_tools and pending_action == PENDING_ACTION_APPLY and pending_ai is not None:
            result = _build_pending_result(
                state=state,
                ai_msg=pending_ai,
                allow_tools=allow_tools,
                skip_user=skip_user,
                log_prefix=log_prefix,
            )
            set_trace_id(None)
            return result

        if allow_tools:
            logger.info("%s: BOUND TOOLS: %s",log_prefix, ", ".join([t.name for t in tools_for_llm]) if (allow_tools and tools_for_llm) else "<none>")
            logger.info("%s: TOOLS IN CATALOG:%s",log_prefix, nombres_wt)
            # Construye el catálogo SOLO cuando se permiten tools
            write_catalog_json,count_cat = build_write_tool_catalog(write_tools,flags)
            sys_catalog = "<<WRITE_TOOLS_CATALOG>>\n" + write_catalog_json + "\n<</WRITE_TOOLS_CATALOG>>"
            logger.info(f"{log_prefix} WRITE-CATALOG: {count_cat} elementos.\n{write_catalog_json}",extra ={"topic":"write_cat"})

        else:

            target_tool_name = None
            # meta.llm_last_tool compacta
            lt_meta = {}

            pi = state.get("pending_info") or {}
            if pi.get("tool"):
                target_tool_name = pi.get("tool")
            else:
                lt_meta = (state.get("meta") or {}).get("last_tool") or {}
                n = lt_meta.get("last_tool_name") or ""
                target_tool_name = n
            
            logger.info(f"{log_prefix} WRITE-CATALOG POST: última tool funcional: {target_tool_name}, {pi}, {lt_meta}")
            logger.info("%s: TOOLS IN CATALOG:%s",log_prefix, nombres_wt)            # Si encontramos la tool, construimos catálogo solo para ella
            
            if target_tool_name:
                chosen = [t for t in write_tools if getattr(t, "name", "") == target_tool_name]
                if chosen:
                    write_catalog_json, count_cat = build_write_tool_catalog(chosen, flags)
                    sys_catalog = "<<WRITE_TOOLS_CATALOG>>\n" + write_catalog_json + "\n<</WRITE_TOOLS_CATALOG>>"
                    logger.info(f"{log_prefix} WRITE-CATALOG POST: {count_cat} elemento {target_tool_name}", extra={"topic": "write_cat_post"})
                else:
                    sys_catalog = ""
                    logger.info(f"{log_prefix} WRITE-CATALOG POST: tool {target_tool_name} no encontrada en write_tools")
            else:
                sys_catalog = ""

        

        msgs_all: List[BaseMessage] = list(state["messages"])

        flags = state.get("flags") or []
        main_flow = (state.get("refs") or {}).get("main_flow") or ""
        main_flow_candidate = (state.get("refs") or {}).get("main_flow_candidate") or ""
        why_old = (state.get("refs") or {}).get("why") or ""
        logger.info("%s: main_flow_old: %s why_old: %s ", log_prefix, main_flow, why_old)

        next_step = ""
        if allow_tools:
            # Determinar si en la llamada anterior se propuso un cambio de procedimiento
            if main_flow_candidate and main_flow_candidate != main_flow:
                next_step = "determinar:procedimiento"
                logger.info(
                    "%s: potencial cambio de procedimiento para main_flow '%s' y flags %s es '%s'",
                    log_prefix,
                    main_flow,
                    flags,
                    next_step,
                )
            else:
                next_step = next_step_for_llm(main_flow, flags)
                if not next_step:
                    next_step = main_flow
                logger.info(
                    "%s: next_step para main_flow '%s' y flags %s es '%s'",
                    log_prefix,
                    main_flow,
                    flags,
                    next_step,
                )

        refs_for_ctx = dict(state.get("refs") or {})
        prev_runtime_proc = refs_for_ctx.get("last_runtime_proc")
        if not prev_runtime_proc:
            prev_runtime_proc = refs_for_ctx.get("last_prompt_proc") or ""
        if allow_tools and next_step:
            if next_step != prev_runtime_proc:
                refs_for_ctx["runtime_message"] = (
                    f"Procedimiento actual: {next_step}. "
                    "Ignora contexto anterior y decide solo con este procedimiento."
                )
                refs_for_ctx["last_runtime_proc"] = next_step

        runtime_message_text = (refs_for_ctx.get("runtime_message") or "").strip()
        if runtime_message_text:
            refs_for_ctx["runtime_message"] = ""

        # 1) Tu contexto operativo dinámico (opcional, sin known_user_fields aquí)
        ctx_txt = _render_context(state.get("context", {}))
        llm_ctx = build_llm_ctx({**state, "refs": refs_for_ctx}, skip_user)
        if allow_tools:
            llm_ctx.pop("uil", None)
        sys_llmctx = ctx_txt + "\n" + f"<<LLM_CTX>>\n{json.dumps(llm_ctx, ensure_ascii=False)}\n<</LLM_CTX>>"

        logger.info("%s:CTX %s",log_prefix,llm_ctx, extra={"pretty": True, "topic": "ctx_full"})
     
        # 5) Finalmente, crea el modelo (con o sin tools_for_llm)
       

        if allow_tools and tools_for_llm:
            model = llm.bind_tools(tools_for_llm) 
            logger.info(f"{log_prefix}: TOOLS BINDEADAS",extra={"topic": "bounded_tools", "pretty": False})
            logger.info(f"{log_prefix}: {dump_llm_object(model, depth=10)}",
                        extra={"topic": "bounded_tools", "pretty": False})
        else:
            model = llm
            


         
        if len(state["messages"]) == 0:
            logger.debug(f"{log_prefix}: No messages to process, returning empty AIMessage")
        else:
            logger.debug("%s:  %s ",log_prefix,state["messages"][-1].content if state["messages"] else "No messages")

        collector = UsageTokenCollector()
        # Importante: pasamos callbacks por config para este run

        pi = llm_ctx.get("pending_info")


        # 6. Construcción del prompt y llamada al LLM
        if allow_tools:
            prompt_tmpl = PROMPT_WITH_TOOLS
            # Supervisor: ve el histórico completo
            msgs_for_prompt: List[BaseMessage] = msgs_all
            
        else:
            prompt_tmpl = PROMPT_POST
            # Auxiliar: conserva los últimos 3 mensajes humanos (si existen)
            last_humans: List[BaseMessage] = []
            for m in reversed(msgs_all):
                if isinstance(m, HumanMessage):
                    last_humans.append(m)
                    if len(last_humans) >= 3:
                        break
            msgs_for_prompt = list(reversed(last_humans))
           
        #runtime_message =((state.get("refs") or {}).get("runtime_message")) or ""
        chat_mode = (state.get("context") or {}).get("chat_mode")
        if not allow_tools:
            proc_llmpt = _compute_proc_llmpt(state,  main_flow)
            logger.info(f"{log_prefix}: PROC_LLMPT: {proc_llmpt}")
        else:
            proc_llmpt = "base"

        
        sys_injected_parts = []
        if runtime_message_text:
            sys_injected_parts.append(runtime_message_text)
        if skip_user:
            sys_injected_parts.append(
                (
                    f"La operación anterior se realizó correctamente. NO lo notifiques al usuario. Ya lo hizao el agente auxiliar."
                     f"Continúa con el  flujo   {main_flow or ''} sin mirar mensajes ni toolcalls, sigue instrucciones en [BLOQUE: TACTICAL]. "
                     
                )
            )
        if sys_injected_parts:
            sys_injected = "\n\n".join(sys_injected_parts)
        else:   
            sys_injected = ""   

        proc_for_prompt = next_step if allow_tools else proc_llmpt
        vars = build_prompt_vars(
            db=db,
            patron = PatronEnum.BASIC_DUAL_AGENT,
            agente = AgenteEnum.ORQUESTADOR_INTERLOCUTOR if allow_tools else AgenteEnum.AUX_EJECUCION,
            empresa_id=empresa_id,
            locale="",
            chat_mode=(state.get("context") or {}).get("chat_mode"),
            tools_catalog_text= sys_catalog, #f allow_tools else "",
            business_catalog_text=(
                prompt_servicios
                if allow_tools
                else ""
            ),
            llm_ctx_text=sys_llmctx,
            summary_text= ((state.get("memory") or {}).get("rolling_summary")) if allow_tools else "",
            cache_ttl_seconds=86400,
            hints="",
            procedimiento= proc_for_prompt,
            reinforce_procedimiento="05:reinforce" if skip_user else None,
            sys_injected=sys_injected,
            trace_id=current_trace_id,
                 
        ) 

        if allow_tools and proc_for_prompt in {"determinar:procedimiento", "definir:procedimiento"}:
            try:
                enabled_funcs = set(SettingsFromDB.get_empresa_function_codes(db, empresa_id)) if empresa_id else set()
                if "tactical_block" in vars:
                    vars["tactical_block"] = _filter_procedure_items_by_functions(
                        vars["tactical_block"],
                        enabled_funcs,
                    )
            except Exception:
                logger.exception("%s: error filtrando procedimiento por funciones habilitadas", log_prefix)
        
        timezone_str = _timezone_from_state(state)

        tz_local = _to_tz(timezone_str)

        def _invoke_with_policy_fallback(prompt_messages):
            """Invoca el modelo y, si salta policy 400, devuelve fallback en idioma del usuario."""
            try:
                msg = model.invoke(prompt_messages, config={"callbacks": [collector]})
                return sanitize_ai_msg_content_on_toolcall(msg), None
            except BadRequestError as e:
                if "content management policy" in str(e).lower():
                    logger.warning("%s: LLM blocked by content policy. Triggering safe fallback.", log_prefix)
                    target_lang = (state.get("lang") or "es").strip().lower()
                    human_msgs: list[str] = []
                    for m in reversed(msgs_all):
                        if isinstance(m, HumanMessage) and (m.content or "").strip():
                            human_msgs.append(m.content)
                            if len(human_msgs) >= 6:
                                break
                    lang_hint = " ".join(reversed(human_msgs)).strip()[:500]
                    base_safe = "No entendí tu última contribución. Por favor reformúlala."
                    safe_prompt = (
                        "El idioma objetivo se indica con un código ISO 639-1.\n"
                        f"Idioma objetivo: {target_lang}\n"
                        "Genera SOLO este mensaje en ese idioma.\n"
                        f"Mensaje base: \"{base_safe}\"\n"
                        f"Texto del usuario (pista de idioma, puede incluir varios mensajes): '''{lang_hint or base_safe}'''"
                    )
                    try:
                        safe_text = (llm_summarizer or model).invoke(safe_prompt).content
                    except Exception:
                        safe_text = base_safe

                    now_dt = datetime.now(tz_local)
                    loc_time = now_dt.strftime("%H:%M:%S del %A %d/%m/%Y")
                    loc_time_iso = now_dt.isoformat()
                    fallback_msg = AIMessage(content=safe_text)
                    new_refs = {
                        "last_user_turn": loc_time,
                        "last_user_turn_iso": loc_time_iso,
                        "skip_user_turn": False,
                        "skip_llm_pt": False,
                         "runtime_message": "",
                    }
                    return None, {
                        "messages": [fallback_msg],
                        "usage": {},
                        "model_name": getattr(model, "model_name", None) or getattr(model, "deployment_name", None),
                        "meta": {"last_node": "llm", "llm_tool_calls": None},
                        "refs": new_refs,
                        "lang": target_lang,
                    }
                raise

         # 1) Primera invocación normal al LLM táctico
        prompt_msgs = prompt_tmpl.format_messages(**vars, messages=msgs_for_prompt)
        
        base_prompt_msgs = prompt_msgs  # conservar el prompt original para reparaciones

        prompt_msgs = _strip_empty_tool_calls(prompt_msgs)
        _log_full_prompt(log_prefix, current_trace_id, prompt_msgs)
        logger.info("%s CALL LLM trace_id=%s", log_prefix, current_trace_id)
        ai_msg, early_res = _invoke_with_policy_fallback(prompt_msgs)
        if early_res:
            set_trace_id(None)
            return early_res
 
        logger.info("%s: FLAGS:%s", log_prefix, flags)
        logger.info("%s: TOOLS: %s", log_prefix, ", ".join(nombres) if nombres else "<none>")

        # 2) Normalizamos (asumo que normalize_ai_message devuelve: clean_msg, why_text, why_dict, extras)
        clean_msg,  why_dict, why_text, _, lang = normalize_ai_message(ai_msg)
        clean_msg = sanitize_ai_msg_content_on_toolcall(clean_msg)

        def _compute_intent_and_change(why_dict_in: dict | None) -> tuple[str, bool]:
            intent_local = (why_dict_in or {}).get("intent")
            obj_local = (why_dict_in or {}).get("object")
            if not intent_local or not obj_local:
                intent_obj_local = ""
            else:
                intent_obj_local = f"{intent_local}:{obj_local}"
            change_main_flow_local = False
            if intent_obj_local and intent_obj_local != main_flow:
                keep_proc = intent_local == "consultar"
                if not keep_proc:
                    for t in vals:
                        meta_t = getattr(t, "metadata", {}) or {}
                        if meta_t.get("intent_object") != intent_obj_local:
                            continue
                        allowed_procs = meta_t.get("allowed_procedures") or []
                        step_prefix = f"{intent_obj_local}:"
                        if "*:*" in allowed_procs or any(
                            ap == intent_obj_local or ap.startswith(step_prefix) for ap in allowed_procs
                        ):
                            keep_proc = True
                        break
                change_main_flow_local = not keep_proc
            return intent_obj_local, change_main_flow_local

        intent_obj, change_main_flow = _compute_intent_and_change(why_dict)

      
        if allow_tools:
            issue = detectar_problema_gran_hermano(
                ai_msg=ai_msg,
                why_text=why_text,
                parsed_why=why_dict,
                main_flow=main_flow,
            )
        else:
            issue = None
        attempts = 0
        mini_model = llm_summarizer

        # 4) Intentamos reparación con Gran Hermano (máx. N intentos)
        while issue and attempts < MAX_GRAN_HERMANO_ATTEMPTS:
            attempts += 1
            time.sleep(1)
            logger.warning(
                "%s[GRAN HERMANO]: intento %s por %s (MAINFLOW: %s):%s",
                log_prefix,
                attempts,
                issue.reason,
                main_flow,
                ai_msg.content,   
            )


            # 4.1) Construimos el nuevo prompt de reparación
            prompt_msgs = construir_prompt_gran_hermano(
                issue,
                prompt_msgs_base=base_prompt_msgs,
                attempt=attempts,
            )

            # 4.2) Reinvocamos al MISMO modelo táctico
            prompt_msgs = _strip_empty_tool_calls(prompt_msgs)
            current_trace_id = uuid4().hex
            set_trace_id(current_trace_id)
            _log_full_prompt(log_prefix, current_trace_id, prompt_msgs)
            logger.info("%s CALL LLM trace_id=%s", log_prefix, current_trace_id)
            ai_msg, early_res = _invoke_with_policy_fallback(prompt_msgs)
            if early_res:
                set_trace_id(None)
                return early_res

            # 4.3) Volvemos a normalizar y re-chequear
            clean_msg, why_dict, why_text, _, lang = normalize_ai_message(ai_msg)
            clean_msg = sanitize_ai_msg_content_on_toolcall(clean_msg)

            issue = detectar_problema_gran_hermano(
                ai_msg=ai_msg,
                why_text=why_text,
                parsed_why=why_dict,
                main_flow=main_flow,
            )
            intent_obj, change_main_flow = _compute_intent_and_change(why_dict)


        intent_obj, change_main_flow = _compute_intent_and_change(why_dict)

        # 5) Si todavía hay issue → escalamos a humano (help_request) y salimos
        if issue:
            tool_calls = getattr(ai_msg, "tool_calls", None) or []
            logger.info("%s: TOOL CALLS ERROR  %s",log_prefix, json.dumps(tool_calls, ensure_ascii=False))
            if issue.kind == "why_not_first_line":
                content_raw = ai_msg.content or ""
                if isinstance(content_raw, list):
                    parts: List[str] = []
                    for seg in content_raw:
                        if isinstance(seg, dict) and seg.get("type") == "text":
                            t = seg.get("text", "")
                            if isinstance(t, str):
                                parts.append(t)
                    content_str = "\n".join(parts)
                else:
                    content_str = str(content_raw)
                logger.error(
                    "%s[GRAN HERMANO]: respuesta LLM con WHY fuera de primera línea:\n%s",
                    log_prefix,
                    content_str,
                )
        
            logger.error(
                "%s[GRAN HERMANO]: agotados intentos de reparación (%s). "
                "Escalando a help_request humano. Motivo: %s",
                log_prefix,
                MAX_GRAN_HERMANO_ATTEMPTS,
                issue.reason,
            )

            fallback = crear_help_request_por_error(
                state=state,          # LGState actual
                issue=issue,
                clean_msg=clean_msg,
                mini_model=mini_model,
            )
            # En este punto YA hemos generado mensaje para el usuario + help_request.
            # Lo normal es que devuelvas `fallback` directamente desde el nodo.
            set_trace_id(None)
            return fallback

        # 6) Caso normal: no hay issue o se ha corregido bien
        #    Aquí sigues con tu flujo normal usando `clean_msg`, `why_text`, `why_dict` y `ai_msg`.
        logger.info("%s[GRAN HERMANO]: respuesta OK tras %s intentos", log_prefix, attempts)

                  
        # 7. Post-proceso de confirmación (si aplica)           
        new_pending = post_invoke_handle_confirmation(clean_msg, state,log_prefix)


        # --- RESULTADOS DEL LLM ------------------------------------------------------
        tool_calls = getattr(ai_msg, "tool_calls", None) or []
        logger.info("%s: TOOL CALLS  %s",log_prefix, json.dumps(tool_calls, ensure_ascii=False))
        logger.info("%s: PENDING_INFO: %s",log_prefix, state.get("pending_info", "{}"),extra={"pretty":True})
        

        # --- ALERTAS DE FLUJO --------------------------------------------------------
        # 1) Estamos pidiendo confirmación pero el LLM NO pidió confirmación ni llamó apply_write_tool
        if (pi and pi.get("stage") == "confirm_asked") and not tool_calls and not (ai_msg.content or "").strip():
            logger.warning("%s: ALERTA: pending_info.stage=confirm_asked pero el LLM respondió vacío (no pidió confirmación).",log_prefix)

        # 2) Si no hay pending_info y el LLM ha emitido >1 write: (dependerá de tu strip posterior)
        w_names = [c.get("name") for c in tool_calls if c.get("type") == "tool_call"]
        if len([n for n in (w_names or []) if n]) > 1:
            logger.warning("%s: ALERTA: El LLM devolvió múltiples tool_calls en un mismo turno: %s",log_prefix, w_names)

             
        # Escribimos métricas y modelo en el estado
        usage = {
            "prompt_tokens": collector.prompt_tokens or None,
            "completion_tokens": collector.completion_tokens or None,
            "total_tokens": collector.total_tokens or None,
        }
        model_name = (
            collector.model_name
            or getattr(model, "model_name", None)
            or getattr(model, "deployment_name", None)
        )
       
        logger.info("%s RESPUESTA LLM trace_id=%s: %s", log_prefix, current_trace_id, ai_msg.content)
        now_dt = datetime.now(tz_local)
        loc_time = now_dt.strftime("%H:%M:%S del %A %d/%m/%Y")
        loc_time_iso = now_dt.isoformat()

                  
        
        # Construcción de refs sin pisar claves previas, solo actualizando las necesarias
        
        new_refs = {}

        # Siempre actualizamos la marca de tiempo del último turno de usuario
        new_refs["last_user_turn"] = loc_time
        new_refs["last_user_turn_iso"] = loc_time_iso
        new_refs["skip_user_turn"]= skip_user
        new_refs["skip_llm_pt"]= False
        
        # Limpiamos runtime_message (siempre puede rellenarse luego por otros nodos)
        new_refs["runtime_message"] = ""

        # Solo el supervisor (allow_tools=True) puede actualizar WHY, MAINFLOW  
        if allow_tools:
            # WHY: diccionario con intent/object/reason/stage...
            if why_dict is not None:
                new_refs["why"] = why_dict

            if not change_main_flow:
                logger.info("%s: MAINFLOW sin cambios: %s",log_prefix, main_flow)
            else:
                logger.info("%s: MAINFLOW con cambio potencial  %s -> %s",log_prefix, main_flow, intent_obj)
                      
            # MAIN_FLOW: INTENT:OBJECT actual, si lo tenemos
            if intent_obj:
                if change_main_flow:
                   #new_refs["main_flow"] = intent_obj
                    new_refs["main_flow_candidate"]= intent_obj
                else:
                    new_refs["main_flow_candidate"] = main_flow
            else:
                new_refs["main_flow_candidate"] = main_flow

            new_refs["why"] = why_dict
            if next_step:
                new_refs["last_prompt_proc"] = next_step
                new_refs["last_runtime_proc"] = next_step

        else:
            # Auxiliar: no puede cambiar main_flow ni why, solo skip_user_turn, cuando aplique
            logger.info("%s: MAINFLOW sin cambios: %s",log_prefix, main_flow)
            logger.info("%s: SKIP_USER: %s ",log_prefix,skip_user)


        # Añade mensaje de sistema para indicar al LLM principal que continúe
        if skip_user:
            sys_msg = SystemMessage(content="Continúa con el procedimiento si procede o ofrece ayuda en caso contrario, usa [BLOQUE: TACTICAL].")
            messages_out = [clean_msg,sys_msg]
            
        else:
            messages_out = [clean_msg]


        if allow_tools:
              new_refs["skip_user_turn"]= False

        result = {
            "messages": messages_out if not allow_tools else [clean_msg],
            "usage": usage,
            "model_name": model_name,
            "meta": {"last_node": "llm", "llm_tool_calls": getattr(ai_msg, "tool_calls", None)}, 
            "refs": new_refs,
        }
        if allow_tools and lang:
            result["lang"] = lang
        else:
            result["lang"] = state.get("lang")
 

        if new_pending:
            result["pending_info"] = new_pending.get("pending_info") or {}
            result["flags"] = new_pending.get("flags") or state.get("flags") or []
            logger.info("%s: UPDATED PENDING INFO POST LLM: %s",log_prefix,new_pending.get("pending_info") or {},extra={"pretty":True})
        
        set_trace_id(None)
        return result
       
    return _llm_node
 
def llm_node_tools_factory_true(get_tools_from_state: Callable[[Dict[str, Any]], Any]) -> Callable[[LGState], dict]:
    return llm_node_factory2(get_tools_from_state,allow_tools=True)

def llm_node_tools_factory_false(get_tools_from_state: Callable[[Dict[str, Any]], Any]) -> Callable[[LGState], dict]:
    return llm_node_factory2(get_tools_from_state,allow_tools=False)
