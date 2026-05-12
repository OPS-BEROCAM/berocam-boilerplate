from typing import List,Dict,Callable,Any,List, Sequence, Tuple, Mapping

from langchain_core.messages import AIMessage,HumanMessage,BaseMessage,SystemMessage,ToolMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from app.graph.utils.prompt_viewer import render_prompt_for_logging
from app.graph.state.state_types import LGState
from app.services.llm import llm, llm_summarizer, llm_tools
from app.services.langfuse import build_langchain_config
from app.services.llm_usage_collector import UsageTokenCollector
from app.graph.utils.gran_hermano import (
    GranHermanoIssue,
    detectar_problema_gran_hermano,
    construir_prompt_gran_hermano,
    crear_help_request_por_error,
)
from typing import List,Optional
from app.graph.make_tools import get_tool_by_name, is_confirmed, get_intent_object_canon
from app.core.container import get_workflow_service
from app.graph.nodes.post_tools_update_node import _unconfirm_acceptance_tool
import re




MAX_GRAN_HERMANO_ATTEMPTS = 3

PENDING_ACTION_APPLY = "apply_pending"
PENDING_ACTION_CONTINUE = "continue"

TASK_CONTEXT_MARKER = "<<<TASK_CONTEXT_START:"

POST_MENU_VISIBLE_TOOLS = {"listar_cuotas_tool"}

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
from app.graph.utils.gestion_pending import (
    classify_pending_response,
    get_pending_rule,
    build_pending_message,
)
from app.graph.utils.classifier import classify_last_message
from app.graph.utils.language_detection import (
    determine_lang_tag,
    ChatMessage as LangChatMessage,
)
from app.graph.utils.entry_menu import (
    build_entry_menu_greeting,
    build_entry_menu_intro,
    build_entry_menu_post_action_intro,
    build_entry_menu_options_payload,
    render_entry_menu_message,
    resolve_entry_action,
    proc_label_from_action,
)
from app.graph.utils.procedure import define_next_procedure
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

def _history_since_cut(
    state: LGState,
    max_msgs: Optional[int] = None,
    max_chars: Optional[int] = None,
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
    if max_msgs and max_msgs > 0 and len(collected) > max_msgs:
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

def _compute_lang_tag_fallback(
    *,
    last_user_message: str,
    history_since_cut: List[Dict[str, Any]],
    fallback: str = "en",
) -> str:
    try:
        history_msgs: List[LangChatMessage] = []
        for item in history_since_cut or []:
            if not isinstance(item, dict):
                continue
            role = str(item.get("role") or "user")
            content = str(item.get("content") or "")
            history_msgs.append(LangChatMessage(role=role, content=content))
        if not history_msgs:
            history_msgs = [LangChatMessage(role="user", content=last_user_message or "")]
        decision = determine_lang_tag(
            last_user_text=last_user_message or "",
            history=history_msgs,
            fallback_lang=fallback,
        )
        return decision.lang or fallback
    except Exception:
        logger.exception("[llm_node] error computing fallback lang_tag, using fallback")
        return fallback

def _apply_updated_args(
    pending_args: Dict[str, Any],
    candidate: Any,
    ask_spec: Optional[str],
    overwrite_keys: Optional[List[str]] = None,
) -> Dict[str, Any]:
    updated = dict(pending_args or {})
    allowed_new_keys = set(updated.keys())
    overwrite_set = {k for k in (overwrite_keys or []) if isinstance(k, str)}
    if isinstance(ask_spec, str) and ask_spec.strip():
        for line in ask_spec.splitlines():
            m = re.match(r"\\s*([A-Za-z0-9_.-]+)\\s*:", line)
            if m:
                allowed_new_keys.add(m.group(1))
        # También recoge claves declaradas como campo=foo.bar en el ask_spec
        for m in re.finditer(r"campo=([A-Za-z0-9_.-]+)", ask_spec):
            allowed_new_keys.add(m.group(1))

    def _is_overwrite(path: str) -> bool:
        if not path:
            return False
        if path in overwrite_set:
            return True
        parts = path.split(".")
        for i in range(1, len(parts)):
            if ".".join(parts[:i]) in overwrite_set:
                return True
        return False

    def _path_allowed(path: str) -> bool:
        if not path:
            return False
        if path in allowed_new_keys:
            return True
        root = path.split(".", 1)[0]
        return root in allowed_new_keys

    def _set_dotted_key(d: Dict[str, Any], dotted: str, value: Any) -> bool:
        """Escribe value siguiendo notación con puntos y soporta índices de lista."""
        if not dotted:
            return False
        parts = dotted.split(".")
        if not parts:
            return False
        cur: Any = d
        for i, p in enumerate(parts[:-1]):
            next_is_index = parts[i + 1].isdigit()
            if p.isdigit():
                idx = int(p)
                if not isinstance(cur, list):
                    return False
                if idx >= len(cur):
                    if not _is_overwrite(dotted):
                        return False
                    while len(cur) <= idx:
                        cur.append({} if not next_is_index else [])
                if cur[idx] is None:
                    cur[idx] = {} if not next_is_index else []
                cur = cur[idx]
            else:
                if not isinstance(cur, dict):
                    return False
                if p not in cur or cur[p] is None:
                    if not _path_allowed(dotted) and not _is_overwrite(dotted):
                        return False
                    cur[p] = {} if not next_is_index else []
                cur = cur[p]
        last = parts[-1]
        if isinstance(cur, list) and last.isdigit():
            idx = int(last)
            if idx >= len(cur):
                if not _is_overwrite(dotted):
                    return False
                while len(cur) <= idx:
                    cur.append(None)
            old_val = cur[idx]
            if not _should_replace_scalar(old_val, value, dotted):
                return False
            cur[idx] = value
            return True
        if isinstance(cur, dict):
            old_val = cur.get(last)
            if not _should_replace_scalar(old_val, value, dotted):
                return False
            cur[last] = value
            return True
        return False

    def _should_replace_scalar(old_val: Any, new_val: Any, path: str) -> bool:
        if _is_missing(new_val):
            return False
        if _is_overwrite(path):
            return True
        return _is_missing(old_val)

    def _merge_values(old_val: Any, new_val: Any, path: str, allow_new: bool) -> tuple[Any, bool]:
        if _is_missing(new_val):
            return old_val, False

        if isinstance(old_val, dict) and isinstance(new_val, dict):
            out = dict(old_val)
            changed = False
            for k, v in new_val.items():
                sub_path = f"{path}.{k}" if path else k
                if k in out:
                    merged, ch = _merge_values(out[k], v, sub_path, allow_new)
                    if ch:
                        out[k] = merged
                        changed = True
                else:
                    if allow_new and not _is_missing(v):
                        out[k] = v
                        changed = True
            return out, changed

        if isinstance(old_val, list) and isinstance(new_val, list):
            out = list(old_val)
            changed = False
            for idx, v in enumerate(new_val):
                sub_path = f"{path}.{idx}" if path else str(idx)
                if idx < len(out):
                    ov = out[idx]
                    if isinstance(ov, dict) and isinstance(v, dict):
                        merged, ch = _merge_values(ov, v, sub_path, allow_new)
                        if ch:
                            out[idx] = merged
                            changed = True
                    elif isinstance(ov, list) and isinstance(v, list):
                        merged, ch = _merge_values(ov, v, sub_path, allow_new)
                        if ch:
                            out[idx] = merged
                            changed = True
                    else:
                        if _should_replace_scalar(ov, v, sub_path):
                            out[idx] = v
                            changed = True
                else:
                    if allow_new and not _is_missing(v):
                        out.append(v)
                        changed = True
            return out, changed

        if _is_overwrite(path):
            return new_val, True

        if _should_replace_scalar(old_val, new_val, path):
            return new_val, True
        return old_val, False

    if isinstance(candidate, dict):
        for k, v in candidate.items():
            if "." in k:
                if not _path_allowed(k) and not _is_overwrite(k):
                    continue
                if _is_missing(v):
                    continue
                _set_dotted_key(updated, k, v)
                continue
            if k in updated:
                merged, changed = _merge_values(updated.get(k), v, k, allow_new=True)
                if changed:
                    updated[k] = merged
                continue
            allow_new = (k in allowed_new_keys) or (k in overwrite_set)
            if allow_new and not _is_missing(v):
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

def handle_pending_info(
    state: LGState,
    *,
    classifier_eval: Optional[Dict[str, Any]] = None,
    write_tools_catalog: Optional[Dict[str, Any]] = None,
    prompt_context: Optional[Dict[str, Any]] = None,
) -> tuple[Optional[AIMessage], str]:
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
    log_prefix = "PENDING:"

    llm_ctx = build_llm_ctx(state)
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
    if prompt_context is None:
        prompt_context = _build_prompt_context(
            state=state,
            llm_ctx_local=llm_ctx_local,
        )

    logger.info(
        "%s pending_before_classifier stage=%s tool=%s ask_spec=%s pending_info=%s",
        log_prefix,
        stage,
        tool,
        ask_spec,
        pending,
        extra={"topic": "pending_rule", "pretty": True},
    )

    if classifier_eval is None:
        try:
            mini_eval = classify_last_message(
                stage=stage,
                llm_ctx=llm_ctx_local,
                history_since_cut=history_since_cut,
                pending_args=args,
                ask_spec=ask_spec,
                last_user_message=last_user_message,
                write_tools_catalog=write_tools_catalog,
                prompt_context=prompt_context,
            )
        except Exception:
            logger.exception("%s: error en clasificador rich; fallback a clasificador básico", log_prefix)
            mini_eval = classify_pending_response(
                stage=stage,
                llm_ctx=llm_ctx_local,
                history_since_cut=history_since_cut,
                pending_args=args,
                ask_spec=ask_spec,
                last_user_message=last_user_message,
            )
    else:
        mini_eval = classifier_eval

    updated_args_from_model = _apply_updated_args(
        args,
        mini_eval.get("updated_args"),
        ask_spec,
        mini_eval.get("overwrite_keys"),
    )
    has_updates = bool(mini_eval.get("has_updates")) or (updated_args_from_model != (args or {}))
    base_intent = mini_eval.get("base_intent") or "QUESTION"
    subtype = mini_eval.get("subtype")
    requires_arg_change = bool(has_updates)
    logger.info(
        "%s pending_eval stage=%s base_intent=%s subtype=%s has_updates=%s",
        log_prefix,
        stage,
        base_intent,
        subtype,
        has_updates,
        extra={"topic": "pending_rule"},
    )

    if main_flow == "determinar:procedimiento" and main_flow != main_flow_candidate:
        base_intent = "CHANGE_INTENT"
        subtype = None
        requires_arg_change = False

    rule = get_pending_rule(
        stage=str(stage),
        base_intent=str(base_intent),
        subtype=str(subtype) if subtype else None,
        requires_arg_change=requires_arg_change,
    )
    if not rule:
        logger.warning(
            "%s pending_rule_missing stage=%s base_intent=%s subtype=%s requires_arg_change=%s",
            log_prefix,
            stage,
            base_intent,
            subtype,
            requires_arg_change,
            extra={"topic": "pending_rule"},
        )
        return None, PENDING_ACTION_CONTINUE

    logger.info(
        "%s pending_rule decision=%s message_type=%s requires_response=%s",
        log_prefix,
        rule.decision,
        rule.message_type,
        rule.requires_response,
        extra={"topic": "pending_rule"},
    )

    message = build_pending_message(
        rule=rule,
        last_user_message=last_user_message,
        llm_ctx=llm_ctx_local,
        pending_args=args,
        updated_args=updated_args_from_model,
        ask_spec=ask_spec,
        condition_text=mini_eval.get("condition_text") or "",
        history_since_cut=history_since_cut,
        prompt_context=prompt_context,
    )

    call_args = updated_args_from_model if has_updates else args
    call = _build_apply_write_call(
        decision=rule.decision,
        tool=tool,
        args=call_args,
        why=why,
        message=message,
    )
    _log_pending_action(
        case_id="R",
        stage=str(stage),
        tool=tool,
        decision=rule.decision,
        main_flow=main_flow,
        main_flow_candidate=main_flow_candidate,
        last_user_message=last_user_message,
        cut_marker_present=cut_marker_present,
        args=call_args or {},
        ask_spec=ask_spec,
        has_updates=has_updates,
    )
    return AIMessage(content="", tool_calls=[call]), PENDING_ACTION_APPLY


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
        type_label = ntype or "any"
        if isinstance(desc, str) and "VIEW=" in desc and "id" not in type_label.lower():
            type_label = f"{type_label}_id"

        field: Dict[str, Any] = {
            "name": name,
            "type": type_label,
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



def skip_user_turn(state: LGState) -> bool:
    val = (state.get("refs") or {}).get("skip_user_turn", False)
    if val:
        logger.info("LLM pidió salto de turno anterior")
    else:
        logger.info("LLM NO pidió salto de turno en turno anterior")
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


def _build_pending_tool_schema(
    pending_tool_name: Optional[str],
    write_tools: List[Any],
    flags: List[str],
) -> Optional[Dict[str, Any]]:
    if not pending_tool_name:
        return None
    chosen = [t for t in write_tools if getattr(t, "name", "") == pending_tool_name]
    if not chosen:
        return None
    try:
        write_catalog_json, _ = build_write_tool_catalog(chosen, flags)
        data = json.loads(write_catalog_json)
        entries = data.get("write_tools_catalog") or []
        if not entries:
            return None
        entry = entries[0]
        return {
            "name": entry.get("name"),
            "schema": entry.get("schema"),
            "intent_object": entry.get("intent_object"),
            "mandatory": entry.get("mandatory"),
        }
    except Exception:
        logger.exception("Error construyendo schema de pending tool %s", pending_tool_name)
        return None
 
 
def _render_context(ctx: dict) -> str:
    # Muestra solo lo útil
    subset = {}
    for k in ("timezone"):
        if k in ctx and ctx[k] is not None:
            subset[k] = ctx[k]
    if not subset:
        return "Contexto operativo: {}"
    return "Contexto operativo:\n" + json.dumps(subset, ensure_ascii=False)


def _build_prompt_context(
    *,
    state: LGState,
    llm_ctx_local: Dict[str, Any],
    prompt_servicios: Optional[str] = None,
    trace_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    try:
        db = (state.get("runnable") or {}).get("db")
        if not db:
            return None
        empresa_id = state.get("empresa_id")
        if prompt_servicios is None:
            empresa_cache_id = empresa_id or SettingsFromDB.get_nestor_empresa_id(db)
            cache_key = catalogo_pricing_cache_key(empresa_cache_id)
            prompt_servicios = CacheCentral.get_or_set(
                db=db,
                key=cache_key,
                compute_fn=lambda uid=empresa_cache_id: build_llm_catalog_pricing_params2(db, uid) if uid else "empresa anónimo",
                ttl=86400,
                model=None,
            )
        ctx_txt = _render_context(state.get("context", {}))
        llm_ctx_text = ctx_txt + "\n" + f"<<LLM_CTX>>\n{json.dumps(llm_ctx_local, ensure_ascii=False)}\n<</LLM_CTX>>"
        return {
            "db": db,
            "empresa_id": empresa_id,
            "business_catalog_text": prompt_servicios,
            "llm_ctx_text": llm_ctx_text,
            "summary_text": (state.get("memory") or {}).get("rolling_summary") or "",
            "chat_mode": (state.get("context") or {}).get("chat_mode"),
            "trace_id": trace_id,
            "callbacks": list(((state.get("runnable") or {}).get("callbacks") or [])),
            "trace_metadata": dict(((state.get("runnable") or {}).get("trace_metadata") or {})),
        }
    except Exception:
        logger.exception("Error construyendo prompt_context")
        return None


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
    lang_override: Optional[str] = None,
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
        "lang": lang_override or state.get("lang"),
    }


def _build_procedure_result(
    *,
    state: LGState,
    ai_msg: AIMessage,
    allow_tools: bool,
    skip_user: bool,
    log_prefix: str,
    lang_override: Optional[str] = None,
    procedure_name: Optional[str] = None,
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
        if procedure_name:
            new_refs["last_prompt_proc"] = procedure_name
            new_refs["last_runtime_proc"] = procedure_name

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

    logger.info("%s: procedure decision handled", log_prefix)

    return {
        "messages": messages_out if not allow_tools else [clean_msg],
        "usage": {},
        "model_name": state.get("model_name"),
        "meta": {"last_node": "llm", "llm_tool_calls": getattr(ai_msg, "tool_calls", None)},
        "refs": new_refs,
        "lang": lang_override or state.get("lang"),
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

        enabled_funcs: set[str] = set()
        try:
            enabled_funcs = (
                set(SettingsFromDB.get_empresa_function_codes(db, empresa_id))
                if empresa_id
                else set()
            )
        except Exception:
            logger.exception("%s: error obteniendo funciones habilitadas de empresa", log_prefix)
            enabled_funcs = set()

        #Obtiene si la últiama tool pidió saltar turno usuario
        skip_user = skip_user_turn(state)
        
        # Catálogo de servicios cacheado para la empresa (solo pricing_params)
        empresa_cache_id = empresa_id or SettingsFromDB.get_nestor_empresa_id(db)
        cache_key = catalogo_pricing_cache_key(empresa_cache_id)
        prompt_servicios = cache.get_or_set(
            db=db,
            key=cache_key,
            compute_fn=lambda uid=empresa_cache_id: build_llm_catalog_pricing_params2(db, uid) if uid else "empresa anónimo",
            ttl=86400,
            model=None,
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

        # Clasificador rich: se invoca siempre (haya o no pending)
        classifier_eval: Optional[Dict[str, Any]] = None
        classifier_prompt_context: Optional[Dict[str, Any]] = None
        llm_ctx_class: Optional[Dict[str, Any]] = None
        write_tools_catalog_for_classifier: Optional[Dict[str, Any]] = None
        history_since_cut = _history_since_cut(state)
        last_user_message = _last_user_message_from_history(history_since_cut)
        refs_now = state.get("refs") or {}
        entry_menu_flows = {"determinar:procedimiento", "definir:procedimiento"}
        classifier_main_flow = str(refs_now.get("main_flow") or "").strip()
        classifier_main_flow_candidate = str(refs_now.get("main_flow_candidate") or "").strip()
        entry_menu_enabled_for_classifier = (
            classifier_main_flow in entry_menu_flows
            or classifier_main_flow_candidate in entry_menu_flows
        )

        # Si hay salto de turno no debe clasificar ni aplicar pending, pero sí construir contexto para que el LLM decida qué hacer (continuar procedimiento o esperar al usuario)
         
        if not skip_user:
            try:
                llm_ctx_class = build_llm_ctx(state)
                llm_ctx_class["enabled_function_codes"] = sorted(enabled_funcs)
                if entry_menu_enabled_for_classifier:
                    llm_ctx_class["entry_menu_options"] = build_entry_menu_options_payload(
                        enabled_funcs,
                        lang_tag=llm_ctx_class.get("uil") or state.get("lang") or "es",
                    )
                else:
                    llm_ctx_class.pop("entry_menu_options", None)
                if _has_task_context_marker(state):
                    llm_ctx_class["last_user_message"] = _last_user_message_from_history(history_since_cut)
                pending_ctx = llm_ctx_class.get("pending_info") or {}
                pending_now = state.get("pending_info") or {}
                stage = pending_now.get("stage") or pending_ctx.get("stage") or "none"
                pending_args = pending_now.get("args") if isinstance(pending_now.get("args"), dict) else {}
                ask_spec = pending_now.get("ask_spec") or pending_ctx.get("ask_spec")
                pending_tool_name = pending_now.get("tool") or pending_ctx.get("tool")
                pending_tool_schema = _build_pending_tool_schema(pending_tool_name, write_tools, flags)
                try:
                    write_catalog_json, _ = build_write_tool_catalog(write_tools, flags)
                    write_tools_catalog_for_classifier = json.loads(write_catalog_json)
                except Exception:
                    logger.exception("%s: error construyendo write_tools_catalog para clasificador", log_prefix)
                classifier_prompt_context = _build_prompt_context(
                    state=state,
                    llm_ctx_local=llm_ctx_class,
                    prompt_servicios=prompt_servicios,
                    trace_id=current_trace_id,
                )
                classifier_eval = classify_last_message(
                    stage=stage,
                    llm_ctx=llm_ctx_class,
                    history_since_cut=history_since_cut,
                    pending_args=pending_args,
                    ask_spec=ask_spec,
                    last_user_message=last_user_message,
                    pending_tool_schema=pending_tool_schema,
                    write_tools_catalog=write_tools_catalog_for_classifier,
                    prompt_context=classifier_prompt_context,
                )
            except Exception:
                logger.exception("%s: error en clasificador rich", log_prefix)
            logger.info(
                "%s: classifier_eval %s",
                log_prefix,
                classifier_eval if classifier_eval is not None else {},
                extra={"pretty": True, "topic": "classifier_eval"},
            )

        classifier_lang_tag = ""
        if classifier_eval:
            classifier_lang_tag = str(classifier_eval.get("lang_tag") or "").strip()

        lang_override = ( classifier_lang_tag or state.get("lang") ).strip() or None

        if lang_override and llm_ctx_class is not None:
            llm_ctx_class = dict(llm_ctx_class)
            llm_ctx_class["uil"] = lang_override

        pending_ai: Optional[AIMessage] = None
        pending_action = PENDING_ACTION_CONTINUE

        #Gestión determinista de pending_info: si el clasificador dice que hay que aplicar acción pendiente, 
        #la aplicamos directamente sin pasar por el LLM (evita errores de clasificación vs generación)

        if allow_tools and state.get("pending_info") is not None:
            pending_ai, pending_action = handle_pending_info(
                state,
                classifier_eval=classifier_eval,
                write_tools_catalog=write_tools_catalog_for_classifier,
                prompt_context=classifier_prompt_context,
            )
        

        nombres_wt = [getattr(t, 'name', None) or getattr(t, '__name__', None) or type(t).__name__ for t in write_tools]
          
 

        if allow_tools and pending_action == PENDING_ACTION_APPLY and pending_ai is not None:
            result = _build_pending_result(
                state=state,
                ai_msg=pending_ai,
                allow_tools=allow_tools,
                skip_user=skip_user,
                log_prefix=log_prefix,
                lang_override=lang_override,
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
        mismatch_synced = False
        why_old = (state.get("refs") or {}).get("why") or ""
        logger.info("%s: main_flow_old: %s why_old: %s ", log_prefix, main_flow, why_old)

        next_step = ""
        if allow_tools:
            # Si hay mismatch entre flujo activo y candidato y no se confirma
            # intención de cambio, descartamos candidato y seguimos flujo actual.
            if main_flow_candidate and main_flow_candidate != main_flow:
                logger.info(
                    "%s: mismatch detectado (%s <- %s). Se descarta candidato y se mantiene main_flow.",
                    log_prefix,
                    main_flow,
                    main_flow_candidate,
                )
                main_flow_candidate = main_flow
                mismatch_synced = True
                if llm_ctx_class is not None:
                    llm_ctx_class = dict(llm_ctx_class)
                    llm_ctx_class["main_flow"] = main_flow
                    llm_ctx_class["main_flow_candidate"] = main_flow_candidate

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

        proc_label = ""
        intent_evidence = ""
        change_intent = False
        entry_choice = ""
        entry_action_raw = ""
        entry_force_menu = False
        is_pregunta_general = False
        is_apertura_social = False
        if classifier_eval:
            proc_label = str(classifier_eval.get("proc_label") or "").strip()
            intent_evidence = str(classifier_eval.get("intent_evidence") or "").strip()
            change_intent = bool(classifier_eval.get("change_intent"))
            entry_choice = str(classifier_eval.get("entry_choice") or "").strip()
            entry_action_raw = str(classifier_eval.get("entry_action") or "").strip()
            entry_force_menu = bool(classifier_eval.get("entry_force_menu"))
        if mismatch_synced and proc_label == "NO_INTENT_FLOW_MISMATCH":
            logger.info(
                "%s: proc_label NO_INTENT_FLOW_MISMATCH neutralizado tras sincronizar main_flow.",
                log_prefix,
            )
            proc_label = ""
        if proc_label == "PREGUNTA_GENERAL" and str(main_flow or "").startswith("crear:solicitud_ayuda"):
            logger.info("%s: PREGUNTA_GENERAL ignorada dentro de crear:solicitud_ayuda", log_prefix)
            proc_label = ""
        elif proc_label == "PREGUNTA_GENERAL":
            logger.info("%s: procedimiento PREGUNTA_GENERAL -> dejar flujo normal", log_prefix)
            is_pregunta_general = True
            proc_label = ""
        if proc_label == "APERTURA_SOCIAL":
            logger.info("%s: procedimiento APERTURA_SOCIAL -> dejar flujo normal", log_prefix)
            is_apertura_social = True
            proc_label = ""

        route_for_proc = next_step in {"determinar:procedimiento", "definir:procedimiento"}
        has_pending_info = bool(state.get("pending_info"))

        if allow_tools and route_for_proc and not has_pending_info and (entry_choice or entry_action_raw):
            resolved_entry_action = resolve_entry_action(entry_choice, entry_action_raw, enabled_funcs)
            resolved_proc_label = proc_label_from_action(resolved_entry_action)
            if resolved_proc_label:
                logger.info(
                    "%s: entry_menu resolved choice=%s raw_action=%s action=%s proc_label=%s",
                    log_prefix,
                    entry_choice or "",
                    entry_action_raw or "",
                    resolved_entry_action,
                    resolved_proc_label,
                    extra={"topic": "entry_menu_routing"},
                )
                proc_label = resolved_proc_label
                intent_evidence = f"entry_action={resolved_entry_action}"
            else:
                logger.info(
                    "%s: entry_menu ignored (choice=%s raw_action=%s no permitido por funciones=%s)",
                    log_prefix,
                    entry_choice or "",
                    entry_action_raw or "",
                    sorted(enabled_funcs),
                    extra={"topic": "entry_menu_routing"},
                )

        route_for_change_intent = (
            (change_intent and not has_pending_info)
            or proc_label == "HELP_REQUEST"
            or proc_label == "CANCELAR_PROCEDIMIENTO"
        )

        # En entrada (determinar/definir), AMBIGUO debe pasar por prompt táctico
        # para que pueda renderizar el menú dinámico (llm_ctx.entry_menu_options).
        if (
            allow_tools
            and route_for_proc
            and not has_pending_info
            and proc_label == "AMBIGUO"
        ):
            logger.info(
                "%s: proc_label AMBIGUO -> se delega al prompt táctico (sin procedure_decision inmediata).",
                log_prefix,
                extra={"topic": "entry_menu_routing"},
            )
            proc_label = ""

        if (
            allow_tools
            and route_for_proc
            and not has_pending_info
            and entry_force_menu
        ):
            llm_ctx_proc = llm_ctx_class or build_llm_ctx(state, lang_tag=lang_override)
            saludo_nombre = ((llm_ctx_proc.get("views") or {}).get("user") or {}).get("nombre")
            menu_lang = lang_override or llm_ctx_proc.get("uil") or state.get("lang") or "es"
            greeting = build_entry_menu_greeting(menu_lang, saludo_nombre)
            intro = build_entry_menu_intro(menu_lang)
            menu_text = render_entry_menu_message(
                enabled_function_codes=enabled_funcs,
                lang_tag=menu_lang,
                greeting=f"[why] INTENT=consultar | OBJECT=procedimiento | REASON=menu de entrada ambiguo | DECISION=ask_data[/]\n\n{greeting}",
                intro=intro,
            )
            ai_msg = AIMessage(content=menu_text)
            result = _build_procedure_result(
                state=state,
                ai_msg=ai_msg,
                allow_tools=allow_tools,
                skip_user=skip_user,
                log_prefix=log_prefix,
                lang_override=lang_override,
                procedure_name=next_step,
            )
            set_trace_id(None)
            return result

        forced_proc_decision: Optional[str] = None
        force_no_tools_from_decision = False
        if allow_tools and proc_label and (route_for_proc or route_for_change_intent):
            try:
                llm_ctx_proc = llm_ctx_class or build_llm_ctx(state, lang_tag=lang_override)
                proc_decision = define_next_procedure(
                    proc_label=proc_label,
                    llm_ctx=llm_ctx_proc,
                    lang_tag=lang_override or "es",
                    intent_evidence=intent_evidence,
                )
                logger.info(
                    "%s: procedure_decision %s",
                    log_prefix,
                    {
                        "proc_label": proc_decision.proc_label,
                        "procedure": proc_decision.procedure,
                        "action": proc_decision.action,
                        "why": proc_decision.why,
                        "message": proc_decision.message,
                        "message_to_user": proc_decision.message_to_user,
                        "route_for_proc": route_for_proc,
                        "route_for_change_intent": route_for_change_intent,
                    },
                    extra={"pretty": True, "topic": "procedure_decision"},
                )

                should_apply = True
                if route_for_change_intent:
                    # Si el enrutador no cambia main_flow, no interceptar.
                    if proc_decision.action not in {"tool_call", "llm_message"}:
                        should_apply = False
                    elif (
                        proc_label != "CANCELAR_PROCEDIMIENTO"
                        and (
                            not proc_decision.procedure
                            or proc_decision.procedure == main_flow
                        )
                    ):
                        should_apply = False

                if should_apply:
                    if proc_decision.action == "tool_call" and proc_decision.tool_call:
                        ai_msg = AIMessage(content="", tool_calls=[proc_decision.tool_call])
                        result = _build_procedure_result(
                            state=state,
                            ai_msg=ai_msg,
                            allow_tools=allow_tools,
                            skip_user=skip_user,
                            log_prefix=log_prefix,
                            lang_override=lang_override,
                            procedure_name=proc_decision.procedure or next_step,
                        )
                        set_trace_id(None)
                        return result
                    if proc_decision.action == "message":
                        ai_msg = AIMessage(content=proc_decision.message or "")
                        result = _build_procedure_result(
                            state=state,
                            ai_msg=ai_msg,
                            allow_tools=allow_tools,
                            skip_user=skip_user,
                            log_prefix=log_prefix,
                            lang_override=lang_override,
                            procedure_name=proc_decision.procedure or next_step,
                        )
                        set_trace_id(None)
                        return result
                    if proc_decision.action == "llm_message":
                        forced_proc_decision = proc_decision.procedure or "crear:respuesta"
                        force_no_tools_from_decision = True
            except Exception:
                logger.exception("%s: error aplicando procedure decision; continuo con LLM", log_prefix)

        proc_for_prompt: Optional[str] = None
        forced_from: Optional[str] = None
        forced_reason: Optional[str] = None
        if allow_tools:
            proc_for_prompt = forced_proc_decision or next_step
            forced_from = proc_for_prompt
            if force_no_tools_from_decision and forced_proc_decision:
                forced_reason = "LLM_MESSAGE"
            if is_pregunta_general:
                proc_for_prompt = "crear:respuesta"
                forced_reason = "PREGUNTA_GENERAL"
            if is_apertura_social:
                # En entrada, dejamos que el prompt táctico de determinar/definir
                # gestione saludo + menú dinámico (entry_menu_options).
                if route_for_proc and not has_pending_info:
                    forced_reason = "APERTURA_SOCIAL_ENTRY"
                else:
                    proc_for_prompt = "apertura:social"
                    forced_reason = "APERTURA_SOCIAL"
        else:
            proc_for_prompt = str((state.get("refs") or {}).get("llm_post_act") or "").strip() or None

        refs_for_ctx = dict(state.get("refs") or {})
        prev_runtime_proc = refs_for_ctx.get("last_runtime_proc")
        if not prev_runtime_proc:
            prev_runtime_proc = refs_for_ctx.get("last_prompt_proc") or ""
        if allow_tools and proc_for_prompt:
            if proc_for_prompt != prev_runtime_proc:
                refs_for_ctx["runtime_message"] = (
                    f"Procedimiento actual: {proc_for_prompt}. "
                    "Ignora contexto anterior y decide solo con este procedimiento."
                )
                refs_for_ctx["last_runtime_proc"] = proc_for_prompt

        runtime_message_text = (refs_for_ctx.get("runtime_message") or "").strip()
        if runtime_message_text:
            refs_for_ctx["runtime_message"] = ""

        # 1) Tu contexto operativo dinámico (opcional, sin known_user_fields aquí)
        ctx_txt = _render_context(state.get("context", {}))
        if lang_override:
            refs_for_ctx["lang"] = lang_override
        llm_ctx = build_llm_ctx(state, lang_tag=lang_override)
        entry_menu_prompt_flows = {"determinar:procedimiento", "definir:procedimiento"}
        show_entry_menu = (
            proc_for_prompt in entry_menu_prompt_flows
            or (
                proc_for_prompt in {"cancelled", "operacion_con_ayuda"}
                and (
                    str(main_flow or "").strip() in entry_menu_prompt_flows
                    or str(main_flow_candidate or "").strip() in entry_menu_prompt_flows
                )
            )
        )
        if show_entry_menu:
            llm_ctx["entry_menu_options"] = build_entry_menu_options_payload(
                enabled_funcs,
                lang_tag=lang_override or llm_ctx.get("uil") or state.get("lang") or "es",
            )
        else:
            llm_ctx.pop("entry_menu_options", None)

        if (
            not allow_tools
            and proc_for_prompt == "operacion_con_ayuda"
            and show_entry_menu
        ):
            menu_lang = lang_override or llm_ctx.get("uil") or state.get("lang") or "es"
            menu_text = render_entry_menu_message(
                enabled_function_codes=enabled_funcs,
                lang_tag=menu_lang,
                intro=build_entry_menu_post_action_intro(menu_lang),
            )
            # Conserva la salida final de tools cuyo resultado es la respuesta;
            # esta rama directa de menú la ocultaría.
            last_indication = (state.get("refs") or {}).get("last_turn_indication")
            if isinstance(last_indication, dict):
                from_tool = str(last_indication.get("from_tool") or "")
                text = str(last_indication.get("text") or "").strip()
                if from_tool in POST_MENU_VISIBLE_TOOLS and text:
                    menu_text = f"{text}\n\n{menu_text}"
            ai_msg = AIMessage(content=menu_text)
            result = _build_procedure_result(
                state=state,
                ai_msg=ai_msg,
                allow_tools=allow_tools,
                skip_user=False,
                log_prefix=log_prefix,
                lang_override=menu_lang,
                procedure_name=proc_for_prompt,
            )
            set_trace_id(None)
            return result
        if mismatch_synced:
            llm_ctx = dict(llm_ctx)
            llm_ctx["main_flow"] = main_flow
            llm_ctx["main_flow_candidate"] = main_flow

        sys_llmctx = ctx_txt + "\n" + f"<<LLM_CTX>>\n{json.dumps(llm_ctx, ensure_ascii=False)}\n<</LLM_CTX>>"
        logger.info(f"{log_prefix}: IDIOMA DE RESPUESTA:{llm_ctx.get('uil')}")
        logger.info("%s:CTX %s",log_prefix,llm_ctx, extra={"pretty": True, "topic": "ctx_full"})
     
        # 5) Finalmente, crea el modelo (con o sin tools_for_llm)
       

        force_no_tools = bool(is_pregunta_general or is_apertura_social or force_no_tools_from_decision)
        if allow_tools and tools_for_llm and not force_no_tools:
            model = llm_tools.bind_tools(tools_for_llm)
            logger.info(
                f"{log_prefix}: TOOLS BINDEADAS",
                extra={"topic": "bounded_tools", "pretty": False},
            )
            logger.info(
                f"{log_prefix}: {dump_llm_object(model, depth=10)}",
                extra={"topic": "bounded_tools", "pretty": False},
            )
        else:
            model = llm if force_no_tools else (llm_tools if allow_tools else llm)
            


         
        if len(state["messages"]) == 0:
            logger.debug(f"{log_prefix}: No messages to process, returning empty AIMessage")
        else:
            logger.debug("%s:  %s ",log_prefix,state["messages"][-1].content if state["messages"] else "No messages")

        collector = UsageTokenCollector()
        # Importante: pasamos callbacks por config para este run
        runnable_ctx = state.get("runnable") or {}
        runtime_callbacks = list(runnable_ctx.get("callbacks") or [])
        runtime_trace_metadata = dict(runnable_ctx.get("trace_metadata") or {})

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
                    f"La operación anterior se realizó correctamente. NO lo notifiques al usuario. Ya lo hizo el agente auxiliar."
                     f"Continúa con el  flujo   {main_flow or ''} sin mirar mensajes ni toolcalls, sigue instrucciones en [BLOQUE: TACTICAL]. "
                     
                )
            )
        if sys_injected_parts:
            sys_injected = "\n\n".join(sys_injected_parts)
        else:   
            sys_injected = ""   

        if not allow_tools:
            proc_for_prompt = proc_llmpt
            forced_from = proc_for_prompt
        if forced_reason and proc_for_prompt != forced_from:
            logger.info(
                "%s: forced_procedure reason=%s from=%s to=%s allow_tools=%s",
                log_prefix,
                forced_reason,
                forced_from or "",
                proc_for_prompt or "",
                allow_tools,
                extra={"topic": "forced_procedure"},
            )
        logger.info(
            "%s: routing_decision proc_label=%s next_step=%s proc_for_prompt=%s force_no_tools=%s",
            log_prefix,
            proc_label or "",
            next_step or "",
            proc_for_prompt or "",
            force_no_tools,
            extra={"topic": "routing_decision"},
        )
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
                if "tactical_block" in vars:
                    vars["tactical_block"] = _filter_procedure_items_by_functions(
                        vars["tactical_block"],
                        enabled_funcs,
                    )
            except Exception:
                logger.exception("%s: error filtrando procedimiento por funciones habilitadas", log_prefix)
        
        timezone_str = _timezone_from_state(state)

        tz_local = _to_tz(timezone_str)

        invoke_metadata = dict(runtime_trace_metadata)
        invoke_metadata.update(
            {
                "node": "llm",
                "allow_tools": allow_tools,
                "procedure": proc_for_prompt or "",
            }
        )
        invoke_config = build_langchain_config(
            callbacks=runtime_callbacks,
            extra_callbacks=[collector],
            metadata=invoke_metadata,
        )

        def _invoke_with_policy_fallback(prompt_messages):
            """Invoca el modelo y, si salta policy 400, devuelve fallback en idioma del usuario."""
            try:
                msg = model.invoke(prompt_messages, config=invoke_config)
                return sanitize_ai_msg_content_on_toolcall(msg), None
            except BadRequestError as e:
                if "content management policy" in str(e).lower():
                    logger.warning("%s: LLM blocked by content policy. Triggering safe fallback.", log_prefix)
                    target_lang = (lang_override or state.get("lang") or "es").strip().lower()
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
                        safe_invoke_config = build_langchain_config(
                            callbacks=runtime_callbacks,
                            metadata={
                                **runtime_trace_metadata,
                                "node": "llm",
                                "fallback": "content_policy",
                            },
                        )
                        safe_text = (llm_summarizer or model).invoke(
                            safe_prompt,
                            config=safe_invoke_config,
                        ).content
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
                current_flow = (main_flow or "").strip()
                same_flow_family = bool(
                    current_flow
                    and (
                        intent_obj_local.startswith(f"{current_flow}:")
                        or current_flow.startswith(f"{intent_obj_local}:")
                    )
                )
                keep_proc = intent_local == "consultar" or same_flow_family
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
            if mismatch_synced:
                new_refs["main_flow"] = main_flow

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
            if proc_for_prompt:
                new_refs["last_prompt_proc"] = proc_for_prompt
                new_refs["last_runtime_proc"] = proc_for_prompt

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
        if lang_override:
            result["lang"] = lang_override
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
