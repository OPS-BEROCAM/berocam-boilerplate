from typing import List,Dict,Callable
from langchain_core.messages import AIMessage,HumanMessage,BaseMessage,SystemMessage
from app.graph.state_types import LGState
from app.services.llm import llm
from app.graph.utils.logger import log_messages_types
from app.services.llm_usage_collector import UsageTokenCollector
from typing import List,Union
 
import json,logging
from app.graph.utils.llm_ctx import build_llm_ctx
from app.graph.utils.llm_policy import POLICY_CONFIRMATION , POLICY_CONFIRMATION_POST_TOOLS
from pydantic import BaseModel
 
#from app.graph.nodes.utils import filtered_tools  # opcional helper
 
from typing import Any, List, Sequence
from app.graph.utils.debug import debug_dump_messages,log_tail_messages
 
# --- DEBUG HELPERS -----------------------------------------------------------
def _flags_str(flags: list | None) -> str:
    return ",".join(flags or [])
 
def _pending_str(pi: dict | None) -> str:
    if not pi:
        return "None"
    return f"{pi.get('stage')}:{pi.get('tool')} args={pi.get('args')}"
 
def _eval_policies(policies: list[list[str]] | None, flags: list[str] | None) -> tuple[bool, list[list[str]]]:
    """DNF: es elegible si existe una sublista cuyos flags ⊆ flags actuales."""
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


def _select_mode(state) -> str:
    ctx = build_llm_ctx(state)
    p = (ctx.get("pending_info") or {})
    flags = state.get("flags") or []

    if p and p.get("stage") == "collecting":
        return "ask_missing_fields"
    if (p and p.get("stage") in {"confirm","confirm_asked"}) or ("needs_confirmation" in flags):
        return "ask_confirmation"

    # si la tool pidió más datos vía flags
    if "awaiting_user_input" in flags:
        return "ask_missing_fields"

    last_tool = next((m for m in reversed(state.get("messages") or []) if getattr(m,"type","")=="tool"), None)
    if last_tool and getattr(last_tool, "name", None) != "confirm_tool":
        return "summarize_last_tool"
    return "general_reply"

def _build_scaffold(mode: str, state, ctx) -> tuple[str, str]:
    # devuelve (system, human)
    if mode == "ask_confirmation":
        p = ctx.get("pending_info") or {}
        tool = p.get("tool", "operación")
        args = p.get("args") or {}
        detalle = ""  # opcional: enriquecer con views (dirección, etc.)
        sys = (
          'No llames herramientas. Responde con UNA sola oración que comience EXACTAMENTE con '
          '"PETICIÓN DE CONFIRMACIÓN: ". Resume qué se ejecutará y pide confirmación explícita (sí/no). '
          'No inventes datos. Idioma: el de la conversación.'
        )
        human = f"Confirmar ejecución de {tool} con {json.dumps(args, ensure_ascii=False)}.{detalle}"
        return sys, human

    if mode == "ask_missing_fields":
        p = ctx.get("pending_info") or {}
        ask = (p.get("ask_spec") or {}).get("missing_fields") or []
        sys = "No llames herramientas. Pide SOLO los campos faltantes, en una o dos frases, idioma de la conversación."
        human = f"Campos faltantes: {', '.join(map(str, ask)) or 'desconocidos'}"
        return sys, human

    if mode == "summarize_last_tool":
        last_tool = next((m for m in reversed(state.get("messages") or []) if getattr(m,"type","")=="tool"), None)
        name = getattr(last_tool, "name", "tool")
        raw  = (getattr(last_tool, "content", "") or "")
        sys = "No llames herramientas. Resume en una frase clara para usuario no técnico. Idioma de la conversación."
        human = f"Resumen humano de la ejecución de {name}: {raw}"
        return sys, human

    # general_reply
    sys = "No llames herramientas. Responde breve y útil usando el objeto LLM_CTX. Idioma de la conversación."
    human = f"<<LLM_CTX>>{json.dumps(ctx, ensure_ascii=False)}<</LLM_CTX>>"
    return sys, human

def build_write_tool_catalog(allowed_tools) -> str:
    catalog = []
    for t in allowed_tools:
        meta = getattr(t, "metadata", {}) or {}
        if not meta.get("write", False):
            continue
        # intenta sacar schema Pydantic si existe
         #--- extrae y normaliza policies ---
        policies = _coerce_policies(meta.get("policies"))
        schema = {}
        try:
            schema_model: BaseModel = getattr(t, "args_schema", None)
            if schema_model and hasattr(schema_model, "model_json_schema"):
                s = schema_model.model_json_schema()
                props = s.get("properties", {}) or {}
                req = set(s.get("required", []) or [])
                schema = {
                    "fields": [
                        {
                            "name": k,
                            "type": props.get(k, {}).get("type", "any"),
                            "required": (k in req),
                            "description": (props.get(k, {}).get("description") or ""),
                        }
                        for k in props.keys()
                    ]
                }
        except Exception:
            pass
 
        catalog.append({
            "name": getattr(t, "name", ""),
            "purpose": getattr(t, "description", "")[:240],
            'policies' : policies,
            "schema": schema,
            "example_confirm_revise": {
                "decision": "revise",
                "tool": getattr(t, "name", ""),
                "args": {f["name"]: "<valor>" for f in schema.get("fields", []) if f.get("required")}
            }
        })
    # Devuelve JSON compacto que el LLM pueda “leer”
    return json.dumps({"write_tools_catalog": catalog}, ensure_ascii=False, indent=2)
 
 
def _render_context(ctx: dict) -> str:
    # Muestra solo lo útil
    subset = {}
    for k in ("timezone", "contact_info", "last_tool", "last_updated_at"):
        if k in ctx and ctx[k] is not None:
            subset[k] = ctx[k]
    if not subset:
        return "Contexto operativo: {}"
    return "Contexto operativo:\n" + json.dumps(subset, ensure_ascii=False)
 
def _upsert_dynamic_system(messages: list[BaseMessage], system: Union[str, SystemMessage], logger,tag="dyn_ctx_v1"):
    if isinstance(system, SystemMessage):
        # recrea para asegurar el tag
        new_sys = SystemMessage(
            content=system.content,
            additional_kwargs={**(system.additional_kwargs or {}), "ctx_tag": tag},
        )
    else:
        new_sys = SystemMessage(content=system, additional_kwargs={"ctx_tag": tag})
    logger.debug("System message a añadir: %s",new_sys)
    msgs = list(messages)
    for i, m in enumerate(msgs):
        if getattr(m, "type", "") == "system" and m.additional_kwargs.get("ctx_tag") == tag:
            msgs[i] = new_sys
            return msgs
 
    j = 0
    while j < len(msgs) and getattr(msgs[j], "type", "") == "system":
        j += 1
    msgs.insert(j, new_sys)
    logger.debug(f"Messages nuevo:{msgs}")
    return msgs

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

def post_invoke_handle_confirmation(
    ai_msg: AIMessage, state: Dict[str, Any]
) -> Tuple[AIMessage, Dict[str, Any]]:
    """
    Si ai_msg contiene 'PETICIÓN DE CONFIRMACIÓN:', limpia el texto
    y actualiza state: pending_info.stage, flags (-needs_confirmation +decision_analisys).
    Devuelve (ai_msg_modificado, state_modificado).
    """
    text = _content_get_text(ai_msg.content) or ""
    if not CONFIRM_TAG_RE.search(text):
        # Nada que hacer
        return ai_msg, state

    # 1) Limpia etiqueta del contenido
    cleaned_text = CONFIRM_TAG_RE.sub("", text, count=1).strip()
    new_content = _content_set_text(ai_msg.content, cleaned_text)
    logging.getLogger(__name__).info("LLM pidió confirmación; limpiando texto y actualizando estado.")


    # 2) Actualiza flags
    flags = [f for f in (state.get("flags") or []) if f != "needs_confirmation"]
    if "decision_analisys" not in flags:
        flags.append("decision_analisys")

    # 3) Actualiza pending_info.stage
    pending = deepcopy(state.get("refs", {}).get("pending_info", {}))
    pending["stage"] = "confirm_asked"

    # 4) Construye nuevo AIMessage preservando metadatos
    new_ai = AIMessage(
        content=new_content,
        additional_kwargs=getattr(ai_msg, "additional_kwargs", {}),
        example=getattr(ai_msg, "example", False),
        id=getattr(ai_msg, "id", None),
        response_metadata=getattr(ai_msg, "response_metadata", None),
    )

    new_state = dict(state)
    new_state["flags"] = flags
    new_state.setdefault("refs", {})  
    new_state["refs"]["pending_info"] = pending
    
    return new_ai, new_state
 
def llm_node_factory2(get_tools_from_state: Callable[[Dict[str, Any]], Any],allow_tools: bool = True) -> Callable[[LGState], dict]:
 
    def _llm_node(state: LGState) -> dict:
       
       
        tools, no_permitidas, obligadas = get_tools_from_state(state)
       
        log = state["runnable"]["logger"] or logging.getLogger(__name__)
         
         # Normaliza lista de objetos tool (vals)
        if isinstance(tools, dict) and not all(isinstance(k, str) for k in tools):
            vals = list(tools.values())
        elif isinstance(tools, dict):  # dict con nombres -> objetos
            vals = [tools[k] for k in tools.keys()]
        else:
            vals = list(tools or [])
       
        nombres = [getattr(t, 'name', None) or getattr(t, '__name__', None) or type(t).__name__ for t in vals] if not (isinstance(tools, dict) and all(isinstance(k, str) for k in tools)) else list(vals)
        log.info("LLM - TOOLS RAW: %s", ", ".join(nombres) if (allow_tools and vals) else "<none>") 
        if allow_tools:
            log.info(f"LLM - FLAGS:{state.get('flags')}")
            #log.info("LLM - TO : %s", ", ".join(nombres))
        else:
            log.info("LLM - AFTER TOOLS: %s", ", ".join(nombres) if nombres else "<none>")
 
        # 1) SOLO exponer tools “invocables” al LLM (READ/SYSTEM). Excluye WRITE.
        # Whitelist de tools "write" que SÍ queremos exponer al LLM
        ALWAYS_BOUND = [] 
                        # [
                        #  "tool_select_address",
                        #  "upsert_cliente_draft_tool",
                        #  "upsert_direccion_draft_tool",
                        # }

        tools_for_llm = [] # Tools que se pasan al LLM (READ + algunas WRITE)
        write_tools = []
        for t in vals:
            meta = getattr(t, "metadata", {}) or {}
            name = getattr(t, "name", "") or type(t).__name__
            is_write = meta.get("write", False)
            if (not is_write) or (name in ALWAYS_BOUND):
                tools_for_llm.append(t)
            if is_write:
                write_tools.append(t)
        
        
                
        nombres_wt = [getattr(t, 'name', None) or getattr(t, '__name__', None) or type(t).__name__ for t in write_tools]  
        if allow_tools:
            log.info("BOUND TOOLS: %s", ", ".join([t.name for t in tools_for_llm]) if (allow_tools and tools_for_llm) else "<none>")
            log.info("TOOLS IN CATALOG:%s", nombres_wt)
            # Construye el catálogo SOLO cuando se permiten tools
            write_catalog_json = build_write_tool_catalog(write_tools)
            sys_catalog = SystemMessage(
                content="<<WRITE_TOOLS_CATALOG>>\n" + write_catalog_json + "\n<</WRITE_TOOLS_CATALOG>>"
            )
        else:
            # No construimos catálogo ni lo inyectamos cuando no se permiten tools
            sys_catalog = None
        msgs: List[BaseMessage] = state["messages"]
 
               # 2) Política de confirmación (siempre)
        if allow_tools:
            sys_policy = SystemMessage(content=POLICY_CONFIRMATION)
            msgs = _upsert_dynamic_system(msgs, sys_policy, log, tag="dyn_policy_v1")
        



 
        # 1) Tu contexto operativo dinámico (opcional, sin known_user_fields aquí)
        ctx_txt = _render_context(state.get("context", {}))
        sys_ctx = SystemMessage(content=ctx_txt) if ctx_txt else None
         
        if sys_ctx:
            msgs = _upsert_dynamic_system(msgs, sys_ctx, log, tag="dyn_ctx_v1")
 
 
        # 3) Inserta el catálogo (para que “conozca” las WRITE pero no pueda llamarlas)
        if allow_tools and sys_catalog is not None:
            msgs = _upsert_dynamic_system(msgs, sys_catalog, log, tag="dyn_write_catalog_v1")
 
       # 4) LLM_CTX con pending_info/flags/etc.
 
        llm_ctx = build_llm_ctx(state)  # {"pending_info": None|{...}, "views": {...}|None, "known_user_fields": {...}|None}
        llm_ctx["flags"]=state["flags"] or []
        llm_ctx["pending_calls"]=state["pending_tool_calls"] or []
        sys_llmctx = SystemMessage(
            content=f"<<LLM_CTX>>\n{json.dumps(llm_ctx, ensure_ascii=False)}\n<</LLM_CTX>>"
        )
        log.info("[LLM_CTX]:%s",sys_llmctx)
        
        msgs = _upsert_dynamic_system(msgs, sys_llmctx, log,tag = "dyn_llmctx_v1")  

        if not allow_tools:
            # === Policy específica para la rama POST-TOOLS ===
            post_sys = SystemMessage(content=POLICY_CONFIRMATION_POST_TOOLS)
            
            # Scaffold de la respuesta post-tools (confirmación, collecting, resumen…)
            msgs = _upsert_dynamic_system(msgs, post_sys, log, tag="dyn_policy_post_v1")
            mode = _select_mode(state)
            log.info(f"LLM POST TOOLS: - MODO SELECCIONADO: {mode}")
            sys, human = _build_scaffold(mode, state, llm_ctx)
            msgs = _upsert_dynamic_system(msgs, sys, log, tag="dyn_order_v1")
            msgs = msgs + [HumanMessage(content=human)]

        # 5) Finalmente, crea el modelo (con o sin tools_for_llm)
         
        if allow_tools and tools_for_llm:
            model = llm.bind_tools(tools_for_llm) 
        else:
            # SIN herramientas vinculadas cuando no se permiten
            model = llm


        if len(state["messages"]) == 0:
            log.debug("[llm_node] No messages to process, returning empty AIMessage")
        else:
            log.debug("[llm_node]  %s ",state["messages"][-1].content if state["messages"] else "No messages")
 
        collector = UsageTokenCollector()
        # Importante: pasamos callbacks por config para este run
         # --- FLOW SNAPSHOT (ANTES DEL LLM) ------------------------------------------
        flags = state.get("flags") or []
        pi = llm_ctx.get("pending_info")
        log.info("FLOW >> FLAGS=[%s] PENDING=%s", _flags_str(flags), _pending_str(pi))
 
        # Lista rápida de WRITE tools elegibles según policies y flags
        
        elig_lines = []
        for wt in write_tools:
            meta = getattr(wt, "metadata", {}) or {}
            pol = _coerce_policies(meta.get("policies"))
            ok, matched = _eval_policies(pol, flags)
            elig_lines.append({
                "tool": getattr(wt, "name", ""),
                "obligtorias": ok,
                "policies": pol,
                "matched": matched
            })
        if elig_lines and allow_tools:
            log.debug("FLOW >> WRITE ELIGIBILITY: %s", json.dumps(elig_lines, ensure_ascii=False))
     
        #log_tail_messages(log, msgs, n=3, level=logging.INFO  )
        debug_dump_messages(msgs, log, per_msg_limit=3000, total_limit=20000,level=logging.DEBUG)
        log.info("LLM - MODEL: %s", getattr(model, "model_name", None) or getattr(model, "deployment_name", None) or "<unknown>"        )
        # 6.  Ejecuta el LLM
        if allow_tools:
            ai_msg = model.invoke(msgs, config={"callbacks": [collector]})
        else:
            log.info("LLM POST TOOLS: Invocando LLM sin tools")
            # ATENCIÓN: no mandamos la clave 'tools' ni 'tool_choice'
            ai_msg = model.invoke(msgs, config={"callbacks": [collector]})
           
            # # Fallback: si en confirmación viene sin texto, generamos la petición
            # txt_post = (_content_get_text(ai_msg.content) or "").strip()
            # pi2 = (state.get("refs", {}) or {}).get("pending_info") or {}
            # if (pi2.get("stage") in {"confirm", "confirm_asked"}) and not txt_post:
            #     tool = pi2.get("tool", "operación")
            #     args = pi2.get("args") or {}
            #     fallback = (
            #         f"PETICIÓN DE CONFIRMACIÓN: ¿Confirmo ejecutar {tool} con "
            #         f"{json.dumps(args, ensure_ascii=False)}? Responde “sí” para confirmar o “no” para cancelar."
            #     )
            #     ai_msg.content = _content_set_text(ai_msg.content, fallback)
            #     log.warning("Fallback de confirmación activado: LLM devolvió texto vacío en confirmación.")
                        
        # 7. Post-proceso de confirmación (si aplica)           
        ai_msg, state = post_invoke_handle_confirmation(ai_msg, state)
        

        # --- RESULTADOS DEL LLM ------------------------------------------------------
        tool_calls = getattr(ai_msg, "tool_calls", None) or []
        try:
            log.info("LLM RAW TEXT: %s", (ai_msg.content or "").strip()[:500])
        except Exception:
            pass
        log.info("LLM TOOL_CALLS: %s", json.dumps(tool_calls, ensure_ascii=False))
        log.info("Pending_info: " + str(state.get("refs", {}).get("pending_info", "{}")))

        # Guardas también en meta como ya haces:
        # "meta": {"last_node": "llm", "llm_tool_calls": getattr(ai_msg, "tool_calls", None)}

        # --- ALERTAS DE FLUJO --------------------------------------------------------
        # 1) Estamos pidiendo confirmación pero el LLM NO pidió confirmación ni llamó confirm_tool
        if (pi and pi.get("stage") == "confirm") and not tool_calls and not (ai_msg.content or "").strip():
            log.warning("ALERTA: pending_info.stage=confirm pero el LLM respondió vacío (no pidió confirmación).")

        # 2) Si no hay pending_info y el LLM ha emitido >1 write: (dependerá de tu strip posterior)
        w_names = [c.get("name") for c in tool_calls if c.get("type") == "tool_call"]
        if len([n for n in (w_names or []) if n]) > 1:
            log.warning("ALERTA: El LLM devolvió múltiples tool_calls en un mismo turno: %s", w_names)

        # 3) Si propone una write no elegible por policies:
        for c in tool_calls:
            name = c.get("name")
            if not name:
                continue
            wt = next((t for t in write_tools if getattr(t, "name", "") == name), None)
            if wt:
                pol = _coerce_policies(getattr(wt, "metadata", {}).get("policies"))
                ok, _m = _eval_policies(pol, flags)
                if not ok:
                    log.warning("ALERTA: LLM propuso '%s' sin cumplir policies %s con flags %s", name, pol, flags)

        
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
        if allow_tools:
            log.info(f"AIMessage: {ai_msg.content}  ")
        else:
            log.info(f"AIMessage (no tools): {ai_msg.content}")
        
        result = {
            "messages": [ai_msg],
            "usage": usage,
            "model_name": model_name,
            "meta": {"last_node": "llm", "llm_tool_calls": getattr(ai_msg, "tool_calls", None)},  }

        if state.get("flags") is not None:
            result["flags"] = state["flags"]
        if state.get("refs") is not None:
            result["refs"] = state["refs"]
            
        return result
       
    return _llm_node
 
def llm_node_tools_factory_true(get_tools_from_state: Callable[[Dict[str, Any]], Any]) -> Callable[[LGState], dict]:
    return llm_node_factory2(get_tools_from_state,allow_tools=True)

def llm_node_tools_factory_false(get_tools_from_state: Callable[[Dict[str, Any]], Any]) -> Callable[[LGState], dict]:
    return llm_node_factory2(get_tools_from_state,allow_tools=False)
