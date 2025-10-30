from typing import List,Dict,Callable,Any,List, Sequence
from langchain_core.messages import AIMessage,HumanMessage,BaseMessage,SystemMessage
from app.graph.state_types import LGState
from app.services.llm import llm
from app.graph.utils.logger import log_messages_types
from app.services.llm_usage_collector import UsageTokenCollector
from typing import List,Union
from app.utils.logger import logger
import json,logging
from app.graph.utils.llm_ctx import build_llm_ctx
from app.graph.utils.llm_policy import SYSTEM_CORE_BASE, STYLE_BASE,TACTICAL_BASE
from pydantic import BaseModel
from app.graph.confirm_flow import   is_write_tool
from app.utils.logger import logger 
from app.graph.utils.prompt_vars   import  build_prompt_vars_phase_cached
from app.services.servicio_catalog_readable import build_llm_catalog_readable 
from app.services.cache_service import CacheCentral  
from pprint import pprint
    

# --- DEBUG HELPERS -----------------------------------------------------------
def _flags_str(flags: list | None) -> str:
    return ",".join(flags or [])
 
def _pending_str(pi: dict | None) -> str:
    if not pi:
        return "None"
    return f"{pi.get('stage')}:{pi.get('tool')} args={pi.get('args')}"
 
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
        sys = "No llames herramientas. Pide la corrección de los errores, en una o dos frases, idioma de la conversación."
        human = f"Campos afectados: {', '.join(map(str, ask)) or 'desconocidos'}"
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
             "purpose": getattr(t, "description", ""),
             'mandatory' : "True"if ok else "False",
             "schema": schema,
            #  "example_confirm_revise": {
            #      "decision": "revise",
            #      "tool": getattr(t, "name", ""),
            #      "args": {f["name"]: "<valor>" for f in schema.get("fields", []) if f.get("required")}
             #}
        })
        count+=1
    # Devuelve JSON compacto que el LLM pueda “leer”
    return json.dumps({"write_tools_catalog": catalog}, ensure_ascii=False, indent=2),count 
 
 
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
    logger.info("CONTENIDO A CONFIRMAR:%s",text)
    if not CONFIRM_TAG_RE.search(text):
        # Nada que hacer
        return ai_msg, state

    # 1) Limpia etiqueta del contenido
    cleaned_text = CONFIRM_TAG_RE.sub("", text, count=1).strip()
    new_content = _content_set_text(ai_msg.content, cleaned_text)
    logger.info("LLM pidió confirmación; limpiando texto y actualizando estado.")


    pending = deepcopy(state.get("refs", {}).get("pending_info", {})) or {}
    if pending:
        # 2) Actualiza flags
        flags = [f for f in (state.get("flags") or []) if f != "needs_confirmation"]
        if "decision_analisys" not in flags:
            flags.append("decision_analisys")

        # 3) Actualiza pending_info.stage
        pending["stage"] = "confirm_asked"   #ESTA LLEGANDO AQUI SIN PENDING ¿es posible?

    else:
        flags = []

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

 
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
def llm_node_factory2(get_tools_from_state: Callable[[Dict[str, Any]], Any],allow_tools: bool = True) -> Callable[[LGState], dict]:
 
    def _llm_node(state: LGState) -> dict:
       

        db = state["runnable"]["db"]
        empresa_id = state["empresa_id"]


        cache = CacheCentral
        prompt_servicios = cache.get_or_set(
            db=db,
            key=f"Catalogo{empresa_id if empresa_id else 'anon'}",
            compute_fn=lambda uid=empresa_id: build_llm_catalog_readable(db, uid) if uid else "empresa anónimo",
            ttl=3600,  # Tiempo de vida en caché, opcional
            model=None  # Si no estás usando un modelo Pydantic, deja None
        )

        PROMPT = ChatPromptTemplate.from_messages([
            # 1) SYSTEM CORE (reglas + contrato y tools)
            ("system",    "{system_core}"),
            ("assistant", "{tools_catalog_block}"),
            # 2) KNOWLEDGE (negocio opcional)
            ("assistant", "{knowledge_block}"),
            # 3) CONTEXTO LLM_CTX (estado técnico de sesión)
            ("assistant", "{llm_ctx_block}"),
            # 4) ESTILO / TONO
            ("assistant", "{style_block}"),
            # 5) GUÍA TÁCTICA
            ("assistant", "{tactical_block}"),
            # 6) HISTORIAL RECIENTE
            MessagesPlaceholder("messages"),
            # 7) ÚLTIMO INPUT DEL USUARIO
            ("user", "{user_input}"),
        ])
    
    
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
        logger.info("LLM - TOOLS RAW: %s", ", ".join(nombres) if (allow_tools and vals) else "<none>") 
        if allow_tools:
            logger.info(f"LLM - FLAGS:{flags}")
            #log.info("LLM - TO : %s", ", ".join(nombres))
        else:
            logger.info("LLM - AFTER TOOLS: %s", ", ".join(nombres) if nombres else "<none>")
 
        # 1) SOLO exponer tools “invocables” al LLM (READ/SYSTEM). Excluye WRITE.
        # Whitelist de tools "write" que SÍ queremos exponer al LLM
        ALWAYS_BOUND = [] 
        tools_for_llm = [] # Tools que se pasan al LLM (READ + algunas WRITE)
        write_tools = []
        for t in vals:
            meta = getattr(t, "metadata", {}) or {}
            name = getattr(t, "name", "") or type(t).__name__
            tags = getattr(t, "tags", []) or []
            is_write =is_write_tool(t)
            if (not is_write) or (name in ALWAYS_BOUND):
                tools_for_llm.append(t)
            if is_write:
                write_tools.append(t)
        nombres_wt = [getattr(t, 'name', None) or getattr(t, '__name__', None) or type(t).__name__ for t in write_tools]  


        if allow_tools:
            logger.info("BOUND TOOLS: %s", ", ".join([t.name for t in tools_for_llm]) if (allow_tools and tools_for_llm) else "<none>")
            logger.info("TOOLS IN CATALOG:%s", nombres_wt)
            # Construye el catálogo SOLO cuando se permiten tools
            write_catalog_json,count_cat = build_write_tool_catalog(write_tools,flags)
            #sys_catalog = SystemMessage(
            #    content="<<WRITE_TOOLS_CATALOG>>\n" + write_catalog_json + "\n<</WRITE_TOOLS_CATALOG>>"
            #)
            sys_catalog = "<<WRITE_TOOLS_CATALOG>>\n" + write_catalog_json + "\n<</WRITE_TOOLS_CATALOG>>"
            logger.info(f"WRITE-CATALOG: {count_cat} elementos.\n{write_catalog_json}",extra ={"topic":"write_cat"})

        else:
            # No construimos catálogo ni lo inyectamos cuando no se permiten tools
            sys_catalog = ""
            

        msgs: List[BaseMessage] = deepcopy(state["messages"])
        
 
        #        # 2) Política de confirmación (siempre)
        # if allow_tools:
        #     sys_policy = SystemMessage(content=POLICY_CONFIRMATION)
        #     msgs = _upsert_dynamic_system(msgs, sys_policy, logger, tag="dyn_policy_v1")
         
        # 1) Tu contexto operativo dinámico (opcional, sin known_user_fields aquí)
        ctx_txt = _render_context(state.get("context", {}))
        
        #sys_ctx = SystemMessage(content=ctx_txt) if ctx_txt else None
        # 
        #if sys_ctx:
        #    msgs = _upsert_dynamic_system(msgs, sys_ctx, logger, tag="dyn_ctx_v1")
 
 
        # 2) Inserta el catálogo (para que “conozca” las WRITE pero no pueda llamarlas)
       # if allow_tools and sys_catalog is not None:
       #     msgs = _upsert_dynamic_system(msgs, sys_catalog, logger, tag="dyn_write_catalog_v1")
 
       # 4) LLM_CTX con pending_info/flags/etc.
 
        llm_ctx = build_llm_ctx(state)  # {"pending_info": None|{...}, "views": {...}|None, "known_user_fields": {...}|None}
        llm_ctx["flags"]=state["flags"] or []
        llm_ctx["pending_calls"]=state["pending_tool_calls"] or []
        sys_llmctx = ctx_txt + "\n" + f"<<LLM_CTX>>\n{json.dumps(llm_ctx, ensure_ascii=False)}\n<</LLM_CTX>>"

        #sys_llmctx = SystemMessage(
        #    content=f"<<LLM_CTX>>\n{json.dumps(llm_ctx, ensure_ascii=False)}\n<</LLM_CTX>>"
        #)
        logger.info("[LLM_CTX]:%s",llm_ctx, extra={"pretty": True, "topic": "ctx_full"})
        
        #msgs = _upsert_dynamic_system(msgs, sys_llmctx, logger,tag = "dyn_llmctx_v1")  

        if not allow_tools:
            # === Policy específica para la rama POST-TOOLS ===
            #post_sys = SystemMessage(content=POLICY_CONFIRMATION_POST_TOOLS)
            
            # Scaffold de la respuesta post-tools (confirmación, collecting, resumen…)
            #msgs = _upsert_dynamic_system(msgs, post_sys, logger, tag="dyn_policy_post_v1")
            mode = _select_mode(state)
            logger.info(f"LLM POST TOOLS: - MODO SELECCIONADO: {mode}")
            sys, human = _build_scaffold(mode, state, llm_ctx)
            #msgs = _upsert_dynamic_system(msgs, sys, logger, tag="dyn_order_v1")
            user_msg = human
        else:
            user_msg = msgs.pop()
        

        # 5) Finalmente, crea el modelo (con o sin tools_for_llm)
         
        if allow_tools and tools_for_llm:
            model = llm.bind_tools(tools_for_llm) 
            logger.info("TOOLS BINDEADAS")
            logger.info(dump_llm_object(model, depth=10),
                        extra={"topic": "bounded_tools", "pretty": False}
)


        else:
            # SIN herramientas vinculadas cuando no se permiten
            model = llm


        if len(state["messages"]) == 0:
            logger.debug("[llm_node] No messages to process, returning empty AIMessage")
        else:
            logger.debug("[llm_node]  %s ",state["messages"][-1].content if state["messages"] else "No messages")

        collector = UsageTokenCollector()
        # Importante: pasamos callbacks por config para este run
         # --- FLOW SNAPSHOT (ANTES DEL LLM) ------------------------------------------
        flags = state.get("flags") or []
        pi = llm_ctx.get("pending_info")
        logger.info("FLOW >> FLAGS=[%s] PENDING=%s", _flags_str(flags), _pending_str(pi))
 
        # Lista rápida de WRITE tools elegibles según policies y flags
        
        # elig_lines = []
        # for wt in write_tools:
        #     meta = getattr(wt, "metadata", {}) or {}
        #     pol = _coerce_policies(meta.get("policies"))
        #     ok, matched = _eval_policies(pol, flags)
        #     elig_lines.append({
        #         "tool": getattr(wt, "name", ""),
        #         "obligtorias": ok,
        #         "policies": pol,
        #         "matched": matched
        #     })
        # if elig_lines and allow_tools:
        #     logger.debug("FLOW >> WRITE ELIGIBILITY: %s", json.dumps(elig_lines, ensure_ascii=False))
     
        #logger.info("LLM - MODEL: %s", getattr(model, "model_name", None) or getattr(model, "deployment_name", None) or "<unknown>"        )
        

        # 6.  Ejecuta el LLM
        
        if allow_tools:
            vars = build_prompt_vars_phase_cached (
                phase="normal",                   # "normal" o "post_tools"
                db=db,
                empresa_id=empresa_id,
                locale="",
                tools_catalog_text=sys_catalog,
                business_catalog_text= prompt_servicios,
                llm_ctx_text= sys_llmctx,
                summary_text=((state or {}).get("memory") or {}).get("rolling_summary"),
                cache_ttl_seconds=3600,
                add_service_catalog_from_db=False,  # déjalo en True si quieres sumar el de BD
            )
            prompt_msgs = PROMPT.format_messages(**vars,messages = msgs, user_input = user_msg)
            logger.info("PROMPT COMPLETO %s",prompt_msgs,extra={"pretty":True,"topic":"full_prompt"})
            logger.info("LLM: Invocando LLM con tools")

            ai_msg = model.invoke(prompt_msgs, config={"callbacks": [collector]})
        else:
            vars = build_prompt_vars_phase_cached (
                phase="post_tools",                   # "normal" o "post_tools"
                db=db,
                empresa_id=empresa_id,
                locale="",
                tools_catalog_text="",
                business_catalog_text= "",
                llm_ctx_text= sys_llmctx,
                summary_text="",
                cache_ttl_seconds=3600,
                add_service_catalog_from_db=False,  
            )
            prompt_msgs = PROMPT.format_messages(**vars,messages = msgs, user_input = user_msg)
            logger.info("PROMPT COMPLETO %s",prompt_msgs,extra={"pretty":True,"topic":"full_prompt"})
            logger.info("LLM POST TOOLS: Invocando LLM sin tools")

            # ATENCIÓN: no mandamos la clave 'tools' ni 'tool_choice'
            ai_msg = model.invoke(prompt_msgs, config={"callbacks": [collector]})
           
                           
        # 7. Post-proceso de confirmación (si aplica)           
        ai_msg, state = post_invoke_handle_confirmation(ai_msg, state)


        # --- RESULTADOS DEL LLM ------------------------------------------------------
        tool_calls = getattr(ai_msg, "tool_calls", None) or []
        try:
            logger.info("LLM RAW TEXT: %s", (ai_msg.content or "").strip()[:500])
        except Exception:
            pass
        logger.info("LLM TOOL_CALLS: %s", json.dumps(tool_calls, ensure_ascii=False))
        logger.info("Pending_info: " + str(state.get("refs", {}).get("pending_info", "{}")))

        # --- ALERTAS DE FLUJO --------------------------------------------------------
        # 1) Estamos pidiendo confirmación pero el LLM NO pidió confirmación ni llamó confirm_tool
        if (pi and pi.get("stage") == "confirm") and not tool_calls and not (ai_msg.content or "").strip():
            logger.warning("ALERTA: pending_info.stage=confirm pero el LLM respondió vacío (no pidió confirmación).")

        # 2) Si no hay pending_info y el LLM ha emitido >1 write: (dependerá de tu strip posterior)
        w_names = [c.get("name") for c in tool_calls if c.get("type") == "tool_call"]
        if len([n for n in (w_names or []) if n]) > 1:
            logger.warning("ALERTA: El LLM devolvió múltiples tool_calls en un mismo turno: %s", w_names)

        # 3) Si propone una write no elegible por policies:
        # for c in tool_calls:
        #     name = c.get("name")
        #     if not name:
        #         continue
        #     wt = next((t for t in write_tools if getattr(t, "name", "") == name), None)
        #     if wt:
        #         pol = _coerce_policies(getattr(wt, "metadata", {}).get("policies"))
        #         ok, _m = _eval_policies(pol, flags)
        #         if not ok:
        #             logger.warning("ALERTA: LLM propuso '%s' sin cumplir policies %s con flags %s", name, pol, flags)

        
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
            logger.info(f"AIMessage: {ai_msg.content}, {usage}  ")
        else:
            logger.info(f"AIMessage (no tools): {ai_msg.content}, {usage}")
        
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
