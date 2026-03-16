"""WhatsApp renderer for Markdown-ish LLM output.

This mirrors the top-level whatsapp_renderer.py for in-app imports.
"""

from __future__ import annotations

import re
from typing import Dict, List, Tuple


def render_whatsapp(
    text: str, *, max_len: int = 1300, keep_multiple_messages: bool = True
) -> List[str]:
    """Render Markdown-ish text into WhatsApp-friendly formatting."""
    if not text:
        return [""]

    text = _normalize_newlines(text)
    text = _rstrip_lines(text)
    text = _strip_latex_blocks(text)
    text = _expand_inline_list_markers(text)
    text = _collapse_numbered_markdown_list_spacing(text)

    text = _convert_fenced_code_blocks_to_monospaced_lines(text)

    protected_text, code_map = _protect_inline_code(text)
    protected_text = _convert_line_prefixes(protected_text)
    protected_text = _convert_links(protected_text)
    protected_text = _convert_italics(protected_text)
    protected_text = _convert_bold(protected_text)
    protected_text = _convert_strikethrough(protected_text)
    protected_text = _normalize_marker_spacing(protected_text)
    text = _restore_inline_code(protected_text, code_map)

    text = text.strip()
    if not keep_multiple_messages:
        return [text]

    return _split_messages(text, max_len=max_len)


def _normalize_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _rstrip_lines(text: str) -> str:
    lines = text.split("\n")
    return "\n".join(line.rstrip() for line in lines)


def _strip_latex_blocks(text: str) -> str:
    # Unwrap common LaTeX math delimiters and simplify commands for WhatsApp text.
    def unwrap_block(match: re.Match[str]) -> str:
        return match.group(1)

    # Block and inline math delimiters.
    text = re.sub(r"\\\[(.*?)\\\]", unwrap_block, text, flags=re.DOTALL)
    text = re.sub(r"\\\((.*?)\\\)", unwrap_block, text, flags=re.DOTALL)

    # Basic command simplifications.
    text = re.sub(r"\\text\{([^}]*)\}", r"\1", text)
    text = text.replace("\\times", "x")
    text = text.replace("\\cdot", "x")
    text = text.replace("\\max", "max")
    text = text.replace("\\min", "min")
    text = text.replace("\\,", " ")
    return text


def _expand_inline_list_markers(text: str) -> str:
    """
    Convierte listas inline del tipo:
      "...: - **Campo:** x - **Campo2:** y"
    en líneas separadas para que WhatsApp las renderice correctamente.

    Se activa solo cuando hay al menos 2 separadores candidatos para evitar
    romper frases cortas con guiones.
    """
    # Solo trata separadores inline: requiere un carácter no-espacio antes.
    # Así evitamos tocar bullets con indentación al inicio de línea ("  - ..."),
    # que antes terminaban con saltos en blanco extra.
    sep_re = re.compile(r"(?<=\S)\s+-\s(?=(?:\*\*|[A-ZÁÉÍÓÚÑ]))")
    matches = list(sep_re.finditer(text))
    if len(matches) < 2:
        return text
    text = sep_re.sub("\n- ", text)
    # Si después de una lista inline viene un encabezado en negrita también inline,
    # lo llevamos a línea nueva para evitar que quede pegado.
    text = re.sub(
        r"(?<![\n-])\s(?=\*\*[A-ZÁÉÍÓÚÑ][^*\n]{0,80}\*\*)",
        "\n",
        text,
    )
    return text


def _collapse_numbered_markdown_list_spacing(text: str) -> str:
    """
    Para listas numeradas Markdown (1./2) ...), colapsa líneas en blanco entre
    ítems consecutivos:
      1. Item A
      
      2. Item B
    ->
      1. Item A
      2. Item B
    """
    pattern = re.compile(
        r"(?m)^(\s*\d+[.)]\s+.*)\n(?:[ \t]*\n)+(?=\s*\d+[.)]\s+)"
    )
    return pattern.sub(r"\1\n", text)


def _convert_fenced_code_blocks_to_monospaced_lines(text: str) -> str:
    lines = text.split("\n")
    out: List[str] = []
    in_fence = False
    fence_buffer: List[str] = []

    def flush_fence() -> None:
        if not fence_buffer:
            return
        for line in fence_buffer:
            if line == "":
                out.append("")
            elif len(line) <= 60 and "`" not in line:
                out.append(f"`{line}`")
            else:
                out.append(f"  {line}")
        fence_buffer.clear()

    for line in lines:
        if line.lstrip().startswith("```"):
            if in_fence:
                flush_fence()
                in_fence = False
            else:
                in_fence = True
            continue

        if in_fence:
            fence_buffer.append(line)
        else:
            out.append(line)

    if in_fence:
        flush_fence()

    return "\n".join(out)


def _protect_inline_code(text: str) -> Tuple[str, Dict[str, str]]:
    code_map: Dict[str, str] = {}
    pattern = re.compile(r"`([^`]+)`")

    def repl(match: re.Match[str]) -> str:
        key = f"<<<CODE{len(code_map)}>>>"
        code_map[key] = match.group(0)
        return key

    return pattern.sub(repl, text), code_map


def _restore_inline_code(text: str, code_map: Dict[str, str]) -> str:
    for key, value in code_map.items():
        text = text.replace(key, value)
    return text


def _convert_line_prefixes(text: str) -> str:
    lines = text.split("\n")
    out: List[str] = []

    hr_pattern = re.compile(r"^\s*([-*_]\s*){3,}\s*$")
    header_pattern = re.compile(r"^\s{0,3}#{1,6}\s+(.*)$")
    quote_pattern = re.compile(r"^\s*>\s?(.*)$")
    bullet_pattern = re.compile(r"^\s*[-*+]\s+(.*)$")
    number_pattern = re.compile(r"^\s*(\d+)[\.\)]\s+(.*)$")

    for line in lines:
        if hr_pattern.match(line):
            continue

        m = header_pattern.match(line)
        if m:
            out.append(m.group(1).strip())
            continue

        m = quote_pattern.match(line)
        if m:
            out.append(m.group(1))
            continue

        m = bullet_pattern.match(line)
        if m:
            out.append(f"• {m.group(1).strip()}")
            continue

        m = number_pattern.match(line)
        if m:
            out.append(f"{m.group(1)}. {m.group(2).strip()}")
            continue

        out.append(line)

    return "\n".join(out)


def _convert_links(text: str) -> str:
    pattern = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
    return pattern.sub(r"\1 (\2)", text)


def _convert_bold(text: str) -> str:
    return re.sub(r"\*\*([^*\n]+?)\*\*", r"*\1*", text)


def _convert_italics(text: str) -> str:
    pattern = re.compile(r"(?<!\*)\*(?!\*)([^*\n]+?)(?<!\*)\*(?!\*)")

    def repl(match: re.Match[str]) -> str:
        inner = match.group(1)
        # Evita convertir expresiones matemáticas: "a * b", "(x*2)", etc.
        if re.search(r"[0-9=()+\-/*]", inner):
            return match.group(0)
        return f"_{inner}_"

    return pattern.sub(repl, text)


def _convert_strikethrough(text: str) -> str:
    return re.sub(r"~~([^~\n]+?)~~", r"~\1~", text)


def _normalize_marker_spacing(text: str) -> str:
    def tighten(marker: str, s: str) -> str:
        pattern = re.compile(
            rf"{re.escape(marker)}[ \t]+([^{re.escape(marker)}\n]+?)[ \t]+{re.escape(marker)}"
        )
        def repl(m: re.Match[str]) -> str:
            inner = m.group(1)
            prev_ch = s[m.start() - 1] if m.start() > 0 else ""
            next_ch = s[m.end()] if m.end() < len(s) else ""
            if marker == "*":
                # Evita fusionar bloques vecinos (ej. "*Total:* ... *Resumen:*")
                # y tocar expresiones matemáticas.
                if prev_ch in ":)" or next_ch in "(*":
                    return m.group(0)
                if re.search(r"[0-9=()+\-/*]", inner):
                    return m.group(0)
            return f"{marker}{inner.strip()}{marker}"

        return pattern.sub(repl, s)

    text = tighten("*", text)
    text = tighten("_", text)
    text = tighten("~", text)
    return text


def _split_messages(text: str, *, max_len: int) -> List[str]:
    if max_len <= 0:
        return [text.strip() if text else ""]

    if len(text) <= max_len:
        return [text.strip()]

    parts: List[str] = []
    remaining = text

    while len(remaining) > max_len:
        cut = remaining.rfind("\n\n", 0, max_len + 1)
        if cut != -1:
            part = remaining[:cut].rstrip()
            remaining = remaining[cut + 2 :].lstrip()
        else:
            cut = remaining.rfind("\n", 0, max_len + 1)
            if cut != -1:
                part = remaining[:cut].rstrip()
                remaining = remaining[cut + 1 :].lstrip()
            else:
                part = remaining[:max_len].rstrip()
                remaining = remaining[max_len:].lstrip()

        if part:
            parts.append(part)
        else:
            break

    if remaining or not parts:
        parts.append(remaining.strip())

    return parts
