# app/graph/utils/prompt_viewer.py  (o donde quieras)

from __future__ import annotations

from typing import Iterable, Set
from langchain_core.messages import BaseMessage


def render_prompt_for_logging(
    msgs: Iterable[BaseMessage],
    *,
    hidden_tags: Set[str] | None = None,
    hidden_roles: Set[str] | None = None,
) -> str:
    """
    Crea una vista legible del prompt completo, en el orden en que se
    enviará al LLM, ocultando bloques marcados con ciertas tags
    (p.ej. [TOOLS_CATALOG], [KNOWLEDGE]) para no volcar contenido
    sensible o demasiado largo en el log.

    - msgs: lista devuelta por prompt_tmpl.format_messages(...)
    - hidden_tags: conjunto de tags (sin corchetes) a ocultar por completo
      en el log. Por defecto: TOOLS_CATALOG, KNOWLEDGE.
    """
    hidden_tags = hidden_tags or {"TOOLS_CATALOG", "KNOWLEDGE"}
    hidden_roles = {r.lower() for r in (hidden_roles or set())}

    def _to_text(m: BaseMessage) -> str:
        content = m.content
        if isinstance(content, list):
            # LangChain/LangGraph: [{"type":"text","text":"..."}]
            parts = []
            for ch in content:
                # Solo mostramos segmentos de texto; ignoramos tool_calls y otros tipos
                if isinstance(ch, dict) and ch.get("type") == "text":
                    parts.append(ch.get("text") or "")
            return "\n".join(parts)
        text = content or ""
        # Algunas cadenas llegan con "\n" literal; las normalizamos a saltos de línea reales
        if isinstance(text, str):
            text = (
                text.replace("\\r\\n", "\n")
                .replace("\\n", "\n")
                .replace("\\r", "\n")
            )
        return text

    def _is_tag_line(line: str) -> str | None:
        s = line.strip()
        if s.startswith("[") and s.endswith("]") and len(s) > 2:
            return s[1:-1].upper()
        return None

    chunks: list[str] = []

    import copy
    safe_msgs = [copy.deepcopy(x) for x in msgs]

    for idx, m in enumerate(safe_msgs, start=1):
        role = getattr(m, "role", None) or getattr(m, "type", "unknown")
        role_l = str(role).lower()
        if role_l in hidden_roles:
            chunks.append(
                f"===== {idx:02d}. {role.upper()} =====\n[OCULTO EN LOG]\n"
            )
            continue
        raw_text = _to_text(m)

        lines = raw_text.splitlines()
        out_lines: list[str] = []
        skipping = False  # estamos dentro de un bloque oculto

        for line in lines:
            tag = _is_tag_line(line)

            if skipping:
                # seguimos saltando hasta encontrar otra tag
                if tag is None:
                    continue

                # cambiamos de tag: dejamos de ocultar si la nueva no está en hidden
                if tag in hidden_tags:
                    # seguimos ocultando; no repetimos el placeholder
                    continue
                else:
                    skipping = False
                    # dejamos caer a la lógica normal de tag visible

            if tag is not None:
                if tag in hidden_tags:
                    skipping = True
                    # ponemos placeholder en el log
                    out_lines.append(f"[{tag}] <OCULTO EN LOG>")
                    continue

            out_lines.append(line)

        clean_text = "\n".join(out_lines).strip()

        chunk = [
            f"===== {idx:02d}. {role.upper()} =====",
            clean_text,
            "",
        ]
        chunks.append("\n".join(chunk))

    return "\n".join(chunks).rstrip()
