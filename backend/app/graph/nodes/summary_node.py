from __future__ import annotations
from typing import Dict, Any, List, Optional
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage, BaseMessage
from app.services.llm import llm, llm_summarizer
# --- helpers ---
def _dialogue_text(msgs: List[BaseMessage]) -> str:
    """Convierte mensajes Human/AI a texto compacto para resumir."""
    lines: List[str] = []
    for m in msgs:
        if isinstance(m, HumanMessage):
            lines.append(f"U: {m.content}")
        elif isinstance(m, AIMessage):
            lines.append(f"A: {m.content}")
    return "\n".join(lines)

def summary_node_factory(keep_last: int = 8):
    """
    Crea un nodo que:
    - Toma mensajes del estado (state['messages'])
    - Resume TODO menos los últimos `keep_last`
    - Actualiza state['memory'].rolling_summary y covered_upto_msg_id
    - NO toca la BD (la persistencia la hace tu nodo 'persist')
    """
    def _summary_node(state: Dict[str, Any]) -> Dict[str, Any]:
        mem: Dict[str, Any] = state.setdefault("memory", {})
        prev_summary: str = mem.get("rolling_summary", "") or ""
        covered_upto: Optional[str] = mem.get("covered_upto_msg_id")

        msgs: List[BaseMessage] = state.get("messages", [])
        if len(msgs) <= keep_last:
            return {}  # nada que resumir

        # tramo “antiguo” candidato a resumir
        to_cover = msgs[:-keep_last]

        # si tenemos marcador previo, evita re-resumir lo cubierto
        if covered_upto:
            # busca el índice del último mensaje cubierto
            idx = -1
            for i, m in enumerate(msgs):
                mid = getattr(m, "id", None)
                if mid == covered_upto:
                    idx = i
                    break
            if idx >= 0:
                to_cover = msgs[idx+1:-keep_last]

        # puede quedar vacío
        if not to_cover:
            return {}

        dialogue = _dialogue_text(to_cover)
        prompt = [
            SystemMessage(content=(
                "Eres un asistente que condensa diálogo. "
                "Devuelve un resumen breve, factual y acumulativo. "
                "Extrae/actualiza datos clave si aparecen (nombre, contacto, dirección, fechas). "
                "No repitas literal; integra lo nuevo sobre el resumen previo."
            )),
            HumanMessage(content=f"Resumen previo:\n{prev_summary}\n\nNuevo diálogo:\n{dialogue}\n\nActualiza el resumen:")

        ]

        try:
            ai = llm_summarizer.invoke(prompt)
            new_summary = (ai.content or "").strip()
        except Exception as e:
            print("[summary_node] error:", repr(e))
            return {}

        new_cov_id = getattr(to_cover[-1], "id", None) or covered_upto
        print(f"Nuevo reusmen:{new_summary}")
        return {
            "memory": {
                "rolling_summary": new_summary,
                "covered_upto_msg_id": new_cov_id,
                "covered_upto_turn": state.get("turn_no", 0),
            }
        }
    return _summary_node
