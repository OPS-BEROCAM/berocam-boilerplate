from typing import List,Dict,Callable,Any,List, Sequence

from langchain_core.messages import AIMessage,HumanMessage,BaseMessage,SystemMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from app.graph.utils.prompt_viewer import render_prompt_for_logging
from app.graph.state.state_types import LGState
from app.services.llm import llm
from app.services.llm_usage_collector import UsageTokenCollector
from typing import List

from app.core.enums.prompt_patterns import (
    PatronEnum,
    AgenteEnum,
    BloqueEnum,
    PATRON_AGENTES,
    AGENTE_BLOQUES,
    AGENTE_SLOTS
)
import json,logging


from app.graph.utils.messages import normalize_ai_message

from app.graph.utils.llm_ctx import build_llm_ctx
from app.graph.utils.llm_policy import SYSTEM_CORE_BASE,SYSTEM_CORE_PT, STYLE_BASE,TACTICAL_BASE
from pydantic import BaseModel
from app.graph.utils.confirm_flow import   is_write_tool
from app.utils.logger import logger 
from app.graph.utils.prompt_vars   import  build_prompt_vars
from app.services.servicio_catalog_readable import build_llm_catalog_readable 
from app.services.cache_service import CacheCentral  
from pprint import pprint
from app.graph.state.pending_info_helpers import update_pending_info_delta

 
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



def skip_user_turn(state) -> str:
    ctx = build_llm_ctx(state)
    p = (ctx.get("pending_info") or {})
    flags = state.get("flags") or []
    skipv = ( state.get("refs") or {}).get("skip_user_turn") or ""

    print (f"valor anterior: {skipv}")
    if p and p.get("stage") == "collecting":
        print("COLLECTING:  PASAMOS EOR EL USUARIO")
        return False
    # En stage=continue no debemos saltarnos al usuario (para evitar bucles)
    if p and p.get("stage") == "continue":
        print("CONTINUE:  PASAMOS POR EL USUARIO")
        return False
    
    meta = state.get("meta") or {}
    llm_last_tool_raw = meta.get("llm_last_tool")
    if isinstance(llm_last_tool_raw, dict) and llm_last_tool_raw:
        print("SIN ERROR: NO PASAMO EOR EL USUARIO", )
        return (llm_last_tool_raw.get("status") !="error")

    
    if (p and p.get("stage") in {"ask_confirm","confirm_asked"}) or ("needs_confirmation" in flags):
        print("CON: PASAMO EOR EL USUARIO")
        return False

    
    return False

 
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
    new_content = _content_set_text(ai_msg.content, cleaned_text)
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
    
])

PROMPT_POST = ChatPromptTemplate.from_messages([
    ("system",    "{system_core}"),
    ("system", "{style_block}"),
    ("system", "{tactical_block}"),
    ("user",  "Usa este contexto para generar la respuesta final al usuario:\n\n{llm_ctx_block}"),  # táctica post-tools (si la tienes)
    MessagesPlaceholder("messages"),           
])



from datetime import datetime
from zoneinfo import ZoneInfo
import pytz

def get_local_datetime_string(timezone_str: str) -> str:
    try:
        tz = pytz.timezone(timezone_str)
    except pytz.UnknownTimeZoneError:
        raise ValueError(f"Zona horaria no válida: {timezone_str}")
    
    from zoneinfo import ZoneInfo
    #TODO: Implementar selección de zona horaria por empresa
    #zona_empresa = ZoneInfo(timezone_str) if timezone_str else ZoneInfo("UTC
    zona_empresa = ZoneInfo("America/Santo_Domingo")

    local_dt = datetime.now(zona_empresa)
    
    return local_dt.strftime("Ultima interacción a las %H:%M:%S del %A %d/%m/%Y en la zona horaria %Z (%z)")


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

        # Catálogo de servicios cacheado para la empresa        
        prompt_servicios = cache.get_or_set(
            db=db,
            key=f"Catalogo{empresa_id if empresa_id else 'anon'}",
            compute_fn=lambda uid=empresa_id: build_llm_catalog_readable(db, uid) if uid else "empresa anónimo",
            ttl=3600,  # Tiempo de vida en caché, opcional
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
            logger.info("%s: BOUND TOOLS: %s",log_prefix, ", ".join([t.name for t in tools_for_llm]) if (allow_tools and tools_for_llm) else "<none>")
            logger.info("%s: TOOLS IN CATALOG:%s",log_prefix, nombres_wt)
            # Construye el catálogo SOLO cuando se permiten tools
            write_catalog_json,count_cat = build_write_tool_catalog(write_tools,flags)
            sys_catalog = "<<WRITE_TOOLS_CATALOG>>\n" + write_catalog_json + "\n<</WRITE_TOOLS_CATALOG>>"
            logger.info(f"{log_prefix} WRITE-CATALOG: {count_cat} elementos.\n{write_catalog_json}",extra ={"topic":"write_cat"})

        else:
            # No construimos catálogo ni lo inyectamos cuando no se permiten tools
            sys_catalog = ""


        msgs_all: List[BaseMessage] = list (state["messages"])
        
 
        # 1) Tu contexto operativo dinámico (opcional, sin known_user_fields aquí)
        ctx_txt = _render_context(state.get("context", {}))
        llm_ctx = build_llm_ctx(state)  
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

        flags = state.get("flags") or []
        pi = llm_ctx.get("pending_info")
        main_flow = (state.get("refs") or {}).get("main_flow") or ""
        why_old  = (state.get("refs") or {}).get("why") or ""
        logger.info("%s: main_flow_old: %s why_old: %s ",log_prefix,main_flow,why_old)


        # 6. Construcción del prompt y llamada al LLM
        if allow_tools:
            prompt_tmpl = PROMPT_WITH_TOOLS
            # Supervisor: ve el histórico completo
            msgs_for_prompt: List[BaseMessage] = msgs_all
            
        else:
            prompt_tmpl = PROMPT_POST
            # Auxiliar: solo ve el último mensaje humano para minimizar ruido
            last_human = next(
                (m for m in reversed(msgs_all) if isinstance(m, HumanMessage)), None
            )
            msgs_for_prompt = [last_human] if last_human else []
           
        #runtime_message =((state.get("refs") or {}).get("runtime_message")) or ""
        vars = build_prompt_vars(
            db=db,
            patron = PatronEnum.BASIC_DUAL_AGENT,
            agente = AgenteEnum.ORQUESTADOR_INTERLOCUTOR if allow_tools else AgenteEnum.AUX_EJECUCION,
            empresa_id=empresa_id,
            locale="",
            tools_catalog_text= sys_catalog if allow_tools else "",
            business_catalog_text=(prompt_servicios if allow_tools else ""),
            llm_ctx_text=sys_llmctx,
            summary_text=((state.get("memory") or {}).get("rolling_summary")),
            cache_ttl_seconds=3600,
            hints="",
            procedimiento= main_flow if allow_tools else ""
                 
        ) 
        
        prompt_msgs = prompt_tmpl.format_messages(**vars, messages=msgs_for_prompt)
        ai_msg = model.invoke(prompt_msgs, config={"callbacks": [collector]})


        logger.info(f"{log_prefix}: FLAGS:{flags}")
        logger.info("%s: TOOLS: %s",log_prefix,", ".join(nombres) if nombres else "<none>")

        clean_msg, why,_,_ = normalize_ai_message(ai_msg)

        if not why:

            logger.info("%s[GRAN HERMANO]:No has incluido WHY : %s (MAINFLOW: %s)",log_prefix, ai_msg.content, main_flow)
            # 1) Construimos el prompt normal
            prompt_msgs = prompt_tmpl.format_messages(**vars, messages=msgs_for_prompt)

            prompt_msgs.append(ai_msg)

            # 2) Añadimos un mensaje system pidiendo repetición con WHY obligatorio
            prompt_msgs.append(
                SystemMessage(
                    content=(
                        "ATENCIÓN: Tu última respuesta no incluía el parámetro WHY. "
                        "Repite la respuesta EXACTA que querías dar, pero esta vez asegurando "
                        "que incluyes un bloque WHY en el mensaje  y/o en los parámetros de las tools invocadas." 
                        "Solo vuelve a generarlo incluyendo el WHY obligatorio."
                    )
                )
            )

            # 3) Volvemos a invocar al modelo con el message system añadido
            ai_msg = model.invoke(prompt_msgs, config={"callbacks": [collector]})

            # 4) Normalizamos otra vez (ahora sí debe venir el WHY)
            clean_msg, why, _, _ = normalize_ai_message(ai_msg)

            if why:
                logger.info("%s[GRAN HERMANO]:Al segundo intento :(MAINFLOW: %s)",log_prefix, main_flow)
            else:
                logger.info("%s[GRAN HERMANO]:No has dado WHY al segundo intento :(MAINFLOW: %s)",log_prefix, main_flow)

      

            
        # 7. Post-proceso de confirmación (si aplica)           
        new_pending = post_invoke_handle_confirmation(ai_msg, state,log_prefix)


        # --- RESULTADOS DEL LLM ------------------------------------------------------
        tool_calls = getattr(ai_msg, "tool_calls", None) or []
        

        logger.info("%s: TOOL CALLS  %s",log_prefix, json.dumps(tool_calls, ensure_ascii=False))
        
        if allow_tools:
            logger.info("%s: PROCEDIMIENTO CARGADO: %s",log_prefix, main_flow)
            logger.info("LLM: PENDING_INFO: %s", state.get("pending_info", "{}"),extra={"pretty":True})
        else:
            logger.info("LLM PT: PENDING_INFO: %s", state.get("pending_info", "{}"),extra={"pretty":True})

        # --- ALERTAS DE FLUJO --------------------------------------------------------
        # 1) Estamos pidiendo confirmación pero el LLM NO pidió confirmación ni llamó apply_write_tool
        if (pi and pi.get("stage") == "ask_confirm") and not tool_calls and not (ai_msg.content or "").strip():
            logger.warning("%s: ALERTA: pending_info.stage=ask_confirm pero el LLM respondió vacío (no pidió confirmación).",log_prefix)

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
       
        logger.info(f"{log_prefix} RESPUESTA LLM: {ai_msg.content}")

        loc_time =get_local_datetime_string("UTC")

        logger.info( "[%s] [WHY ANTES DE CAMBIOS] %s", log_prefix,  why_old,
            extra={"pretty": True, "topic": "why"})
        # POST-TOOLS (agente auxiliar) NO debe cambiar el WHY de flujo principal:
        # reutilizamos el WHY previo solo para logging/cálculos locales.
        if not allow_tools:
            why = (why_old or {}).copy()

        why_dict = (why or {}).copy()

        intent = why_dict.get("intent")
        obj = why_dict.get("object")
        if not intent or not obj: 
            intent_obj = ""
        else:
            intent_obj = f"{intent}:{obj}"

        logger.info( "[%s] [WHY] %s", log_prefix,  why,
            extra={"pretty": True, "topic": "why"})
        
        if not allow_tools:
            viewer = render_prompt_for_logging(
                prompt_msgs,
                hidden_tags={"TOOLS_CATALOG", "KNOWLEDGE"},
            )
            
            logger.info(
                "%s PROMPT AGENTE AUXILIAR\n%s",
                log_prefix,
                viewer,
                extra={"pretty": True, "topic": "full_prompt_aux"},
            )
        else:
            if why_old != why:
                viewer = render_prompt_for_logging(
                    prompt_msgs,
                    hidden_tags={"TOOLS_CATALOG", "KNOWLEDGE"},
                )
                logger.info(
                    "%s PROMPT COMPLETO\n%s",
                    log_prefix,
                    viewer,
                    extra={
                        "pretty": True,
                        "topic": "full_prompt",
                        "force_multiline": True,
                    },
                )
            else:
                logger.info("%s PROMPT  SIN CAMBIOS\n", log_prefix)

        # Construcción de refs sin pisar claves previas
        old_refs = (state.get("refs") or {}).copy()
        new_refs = dict(old_refs)

        # Siempre actualizamos la marca de tiempo del último turno de usuario
        new_refs["last_user_turn"] = loc_time

        # Limpiamos runtime_message (siempre puede rellenarse luego por otros nodos)
        new_refs["runtime_message"] = ""

        # Solo el supervisor (allow_tools=True) puede actualizar WHY y MAIN_FLOW
        if allow_tools:
            # WHY: diccionario con intent/object/reason/stage...
            if why is not None:
                new_refs["why"] = why

            # MAIN_FLOW: INTENT:OBJECT actual, si lo tenemos
            if intent_obj:
                new_refs["main_flow"] = intent_obj

        if not allow_tools:
            skip_user = skip_user_turn(state)
        else: 
            skip_user = False
        new_refs["skip_user_turn"]=skip_user
         
        
 
        result = {
            "messages": [clean_msg],
            "usage": usage,
            "model_name": model_name,
            "meta": {"last_node": "llm", "llm_tool_calls": getattr(ai_msg, "tool_calls", None)}, 
            "refs": new_refs,
                  }


        if new_pending:
            result["pending_info"] = new_pending.get("pending_info") or {}
            result["flags"] = new_pending.get("flags") or state.get("flags") or []
            logger.info("%s: UPDATED PENDING INFO POST LLM: %s",log_prefix,new_pending.get("pending_info") or {},extra={"pretty":True})
        
        return result
       
    return _llm_node
 
def llm_node_tools_factory_true(get_tools_from_state: Callable[[Dict[str, Any]], Any]) -> Callable[[LGState], dict]:
    return llm_node_factory2(get_tools_from_state,allow_tools=True)

def llm_node_tools_factory_false(get_tools_from_state: Callable[[Dict[str, Any]], Any]) -> Callable[[LGState], dict]:
    return llm_node_factory2(get_tools_from_state,allow_tools=False)
