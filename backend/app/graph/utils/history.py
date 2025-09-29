from __future__ import annotations
from typing import List
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage, BaseMessage

from app.crud import get_session_messages  # devuelve objetos con .is_user, .content

def load_history_from_db(db, session_id) -> List[BaseMessage]:
    """
    Convierte la tabla chatmessage en mensajes LangChain.
    Solo Human/AI: los ToolMessage antiguos NO se usan para nuevos turnos.
    """
    rows = get_session_messages(db, session_id)
    out: List[BaseMessage] = []
    for r in rows:
        out.append(HumanMessage(content=r.content) if r.is_user else AIMessage(content=r.content))
    return out

def last_n(messages: List[BaseMessage], n: int = 16) -> List[BaseMessage]:
    """Recorta por número de mensajes (simple y robusto)."""
    return messages[-n:]

def build_messages_for_llm(
    *,
    system_prompt: str,
    rolling_summary: str | None,
    history_msgs: List[BaseMessage],
    user_text: str,
) -> List[BaseMessage]:
    """
    Devuelve la ventana final para el LLM:
    [System] + [Resumen previo (opcional)] + [historial recortado] + [Human actual]
    """
     
    msgs: List[BaseMessage] = [SystemMessage(content=system_prompt)]
    if rolling_summary:
        msgs.append(SystemMessage(content=f"[Resumen previo]\n{rolling_summary.strip()}"))
    msgs.extend(history_msgs)
    if user_text:
        msgs.append(HumanMessage(content=user_text))
    return msgs
