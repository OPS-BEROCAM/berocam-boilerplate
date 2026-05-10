from __future__ import annotations

from dataclasses import dataclass
import unicodedata
import re
from typing import Dict, Iterable, List, Tuple

from app.core.enums.empresa_functions import EmpresaFunctionalityEnum
from app.graph.i18n.entry_menu_texts import ENTRY_MENU_COPY, ENTRY_MENU_LABELS


@dataclass(frozen=True)
class EntryMenuOption:
    label_key: str
    action: str
    proc_label: str
    required_functions: Tuple[str, ...] = ()
    synonyms: Tuple[str, ...] = ()
    show_in_menu: bool = True


_NON_ALNUM_RE = re.compile(r"[^\w]+", re.UNICODE)
_WS_RE = re.compile(r"\s+")
_ENTRY_MENU_NUMBER_RE = re.compile(r"^(?:opcion|opción)?\s*([1-9])$")


ENTRY_MENU_OPTIONS: Tuple[EntryMenuOption, ...] = (
    EntryMenuOption(
        label_key="hire_service",
        action="crear:orden",
        proc_label="CONTRATAR",
        required_functions=(EmpresaFunctionalityEnum.ORDENES.value,),
        synonyms=("contratar", "crear orden", "nueva orden", "solicitar servicio", "reservar servicio"),
    ),
    EntryMenuOption(
        label_key="modify_service",
        action="actualizar:orden",
        proc_label="MODIFICAR_CONTRATADO",
        required_functions=(EmpresaFunctionalityEnum.ORDENES.value,),
        synonyms=("modificar orden", "cambiar orden", "actualizar orden", "editar orden"),
    ),
    EntryMenuOption(
        label_key="cancel_service",
        action="eliminar:orden",
        proc_label="CANCELAR",
        required_functions=(EmpresaFunctionalityEnum.ORDENES.value,),
        synonyms=("cancelar orden", "eliminar orden", "anular orden", "borrar orden"),
    ),
    EntryMenuOption(
        label_key="request_quote",
        action="crear:cotizacion",
        proc_label="COTIZACION",
        required_functions=(EmpresaFunctionalityEnum.ORDENES.value,),
        synonyms=("cotizar", "cotizacion", "cotización", "presupuesto", "precio", "precios"),
    ),
    EntryMenuOption(
        label_key="manage_access",
        action="crear:acceso",
        proc_label="ACCESOS_INVITADOS",
        required_functions=(EmpresaFunctionalityEnum.ACCESOS.value,),
        synonyms=("crear acceso", "nuevo acceso", "dar acceso", "invitar", "acceso invitado"),
    ),
    EntryMenuOption(
        label_key="modify_access",
        action="actualizar:acceso",
        proc_label="ACCESOS_INVITADOS_MODIFICAR",
        required_functions=(EmpresaFunctionalityEnum.ACCESOS.value,),
        synonyms=("modificar acceso", "cambiar acceso", "actualizar acceso"),
    ),
    EntryMenuOption(
        label_key="cancel_access",
        action="eliminar:acceso",
        proc_label="ACCESOS_INVITADOS_CANCELAR",
        required_functions=(EmpresaFunctionalityEnum.ACCESOS.value,),
        synonyms=("cancelar acceso", "eliminar acceso", "revocar acceso", "borrar acceso"),
    ),
    EntryMenuOption(
        label_key="view_fees",
        action="consultar:cuotas",
        proc_label="CUOTAS_CONSULTAR",
        required_functions=(EmpresaFunctionalityEnum.CUOTAS.value,),
        synonyms=("cuotas", "consultar cuotas", "ver cuotas"),
    ),
    EntryMenuOption(
        label_key="human_help",
        action="crear:solicitud_ayuda",
        proc_label="HELP_REQUEST",
        synonyms=("hablar con humano", "agente humano", "soporte humano", "ayuda humana"),
    ),
    EntryMenuOption(
        label_key="about_services",
        action="crear:respuesta",
        proc_label="PREGUNTA_GENERAL",
        synonyms=("informacion", "información", "informarme", "informacion general", "información general"),
        show_in_menu=False,
    ),
)


PROC_LABEL_BY_ACTION: Dict[str, str] = {opt.action: opt.proc_label for opt in ENTRY_MENU_OPTIONS}

ENTRY_NON_OPERATIONAL_HINTS: Tuple[str, ...] = (
    "empleo",
    "vacante",
    "busco trabajo",
    "oferta laboral",
    "enviar cv",
    "enviar curriculum",
    "enviar currículum",
    "curriculum",
    "currículum",
    "hoja de vida",
    "reclutamiento",
    "recursos humanos",
    "rrhh",
)

ENTRY_OUT_OF_CATALOG_HINTS: Tuple[str, ...] = (
    "oferta",
    "promocion",
    "promoción",
    "promo",
    "descuento",
    "cupon",
    "cupón",
)

ENTRY_MENU_REQUEST_HINTS: Tuple[str, ...] = (
    "menu",
    "option",
    "options",
    "opcion",
    "opciones",
    "opcions",
)


def _canon_text(text: str) -> str:
    s = (text or "").lower()
    s = _NON_ALNUM_RE.sub(" ", s)
    s = _WS_RE.sub(" ", s).strip()
    return s


def _lang_key(lang_tag: str | None) -> str:
    raw = str(lang_tag or "").strip().lower().replace("_", "-")
    base = raw.split("-", 1)[0] if raw else "es"
    if base in ENTRY_MENU_COPY:
        return base
    return "en" if base else "es"


def _strip_accents(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


def entry_menu_label(label_key: str, lang_tag: str | None = None, fallback_label: str = "") -> str:
    lang_key = _lang_key(lang_tag)
    labels = ENTRY_MENU_LABELS.get(lang_key) or ENTRY_MENU_LABELS["en"]
    return labels.get(str(label_key or "").strip()) or fallback_label or str(label_key or "").strip()


def build_entry_menu_greeting(lang_tag: str | None = None, user_name: str | None = None) -> str:
    lang_key = _lang_key(lang_tag)
    greeting = (ENTRY_MENU_COPY.get(lang_key) or ENTRY_MENU_COPY["en"]).get("greeting") or "Hello"
    if user_name:
        return f"{greeting} {str(user_name).strip()}".strip()
    return greeting


def build_entry_menu_intro(lang_tag: str | None = None) -> str:
    lang_key = _lang_key(lang_tag)
    return (ENTRY_MENU_COPY.get(lang_key) or ENTRY_MENU_COPY["en"]).get("intro") or ""


def build_entry_menu_post_action_intro(lang_tag: str | None = None) -> str:
    lang_key = _lang_key(lang_tag)
    return (ENTRY_MENU_COPY.get(lang_key) or ENTRY_MENU_COPY["en"]).get("post_action_intro") or ""


def build_entry_menu_options_payload(
    enabled_function_codes: Iterable[str] | None,
    *,
    lang_tag: str | None = None,
) -> List[Dict[str, str | int]]:
    payload: List[Dict[str, str | int]] = []
    for idx, option in enumerate(allowed_entry_menu_options(enabled_function_codes), start=1):
        payload.append(
            {
                "number": idx,
                "label": entry_menu_label(option.label_key, lang_tag, fallback_label=option.label_key),
                "action": option.action,
                "proc_label": option.proc_label,
            }
        )
    return payload


def _tokenize(text: str) -> Tuple[str, ...]:
    canon = _canon_text(text)
    if not canon:
        return ()
    return tuple(tok for tok in canon.split(" ") if tok)


def _enabled_codes_set(enabled_function_codes: Iterable[str] | None) -> set[str]:
    if not enabled_function_codes:
        return set()
    return {
        str(code).strip().lower()
        for code in enabled_function_codes
        if isinstance(code, str) and str(code).strip()
    }


def _is_option_enabled(option: EntryMenuOption, enabled_codes: set[str]) -> bool:
    if not option.required_functions:
        return True

    required = {str(code).strip().lower() for code in option.required_functions if str(code).strip()}
    if not required:
        return True

    # Compatibilidad retro: si no hay features informadas, "ordenes" se asume activa.
    if (
        not enabled_codes
        and EmpresaFunctionalityEnum.ORDENES.value in required
    ):
        return True

    return bool(required & enabled_codes)


def _contains_any_phrase(text: str, phrases: Iterable[str]) -> bool:
    if not text:
        return False
    for phrase in phrases:
        if phrase and phrase in text:
            return True
    return False


def allowed_entry_menu_options(enabled_function_codes: Iterable[str] | None) -> List[EntryMenuOption]:
    enabled_codes = _enabled_codes_set(enabled_function_codes)
    return [
        opt
        for opt in ENTRY_MENU_OPTIONS
        if opt.show_in_menu and _is_option_enabled(opt, enabled_codes)
    ]


def allowed_entry_actions(enabled_function_codes: Iterable[str] | None) -> List[str]:
    return [opt.action for opt in allowed_entry_menu_options(enabled_function_codes)]


def allowed_entry_proc_labels(enabled_function_codes: Iterable[str] | None) -> List[str]:
    return [opt.proc_label for opt in allowed_entry_menu_options(enabled_function_codes)]


def render_entry_menu_message(
    *,
    enabled_function_codes: Iterable[str] | None,
    lang_tag: str | None = None,
    intro: str = "",
    greeting: str = "",
) -> str:
    options = allowed_entry_menu_options(enabled_function_codes)
    lang_key = _lang_key(lang_tag)
    copy = ENTRY_MENU_COPY.get(lang_key) or ENTRY_MENU_COPY["en"]
    lines: List[str] = []

    if greeting:
        lines.append(greeting.strip())

    if intro:
        lines.append(intro.strip())

    if options:
        if lines:
            lines.append("")
        lines.append(copy["available"])
        for idx, option in enumerate(options, start=1):
            lines.append(f"{idx}. {entry_menu_label(option.label_key, lang_key, fallback_label=option.label_key)}")
        lines.append("")
        lines.append(copy["choose"])

    return "\n".join(lines).strip()


def _option_candidates(option: EntryMenuOption) -> Tuple[str, ...]:
    seen: set[str] = set()
    candidates: List[str] = []
    translated_labels = [
        labels.get(option.label_key)
        for labels in ENTRY_MENU_LABELS.values()
        if labels.get(option.label_key)
    ]
    for raw in (*translated_labels, *option.synonyms):
        canon = _canon_text(raw)
        if canon and canon not in seen:
            seen.add(canon)
            candidates.append(canon)
        canon_ascii = _canon_text(_strip_accents(raw))
        if canon_ascii and canon_ascii not in seen:
            seen.add(canon_ascii)
            candidates.append(canon_ascii)
    return tuple(candidates)


def _candidate_match_score(msg: str, msg_tokens: set[str], candidate: str) -> int:
    if not msg or not candidate:
        return 0

    cand_tokens = tuple(tok for tok in candidate.split(" ") if tok)
    if not cand_tokens:
        return 0

    if msg == candidate:
        return 100 + len(cand_tokens)

    if candidate in msg:
        return 80 + len(cand_tokens)

    if len(cand_tokens) == 1 and cand_tokens[0] in msg_tokens:
        return 60

    if all(tok in msg_tokens for tok in cand_tokens):
        return 40 + len(cand_tokens)

    return 0


def detect_entry_choice_action(
    last_user_message: str,
    enabled_function_codes: Iterable[str] | None = None,
) -> tuple[str, str]:
    msg = _canon_text(last_user_message)
    if not msg:
        return "", ""

    m = _ENTRY_MENU_NUMBER_RE.match(msg)
    if m:
        return str(m.group(1) or "").strip(), ""

    msg_tokens = set(_tokenize(msg))
    best_action = ""
    best_score = 0
    for option in allowed_entry_menu_options(enabled_function_codes):
        for candidate in _option_candidates(option):
            score = _candidate_match_score(msg, msg_tokens, candidate)
            if score > best_score:
                best_score = score
                best_action = option.action

    return "", best_action


def detect_entry_non_operational(last_user_message: str) -> bool:
    msg = _canon_text(last_user_message)
    if not msg:
        return False
    if _contains_any_phrase(msg, ENTRY_NON_OPERATIONAL_HINTS):
        return True
    # "trabajo" se considera no operativo solo con contexto laboral.
    if "trabajo" in msg and _contains_any_phrase(
        msg, ("busco", "vacante", "puesto", "empleo", "cv", "curriculum", "currículum")
    ):
        return True
    return False


def detect_entry_out_of_catalog(last_user_message: str) -> bool:
    msg = _canon_text(last_user_message)
    if not msg:
        return False
    has_offer_signal = _contains_any_phrase(msg, ENTRY_OUT_OF_CATALOG_HINTS)
    if not has_offer_signal:
        return False
    has_amount_signal = bool(re.search(r"\b\d{2,}\b", msg))
    has_currency_signal = _contains_any_phrase(
        msg, ("rd$", "usd", "eur", "euros", "pesos", "$")
    )
    return has_amount_signal or has_currency_signal


def detect_entry_menu_request(last_user_message: str) -> bool:
    msg = _canon_text(last_user_message)
    if not msg:
        return False
    msg_ascii = _canon_text(_strip_accents(last_user_message))
    tokens = set(_tokenize(msg_ascii or msg))
    if "menu" in tokens:
        return True
    if tokens and tokens.issubset(set(ENTRY_MENU_REQUEST_HINTS)):
        return True
    return False


def resolve_entry_action(
    entry_choice: str,
    entry_action: str,
    enabled_function_codes: Iterable[str] | None,
) -> str:
    options = allowed_entry_menu_options(enabled_function_codes)
    choice = str(entry_choice or "").strip()
    action = str(entry_action or "").strip()

    if choice.isdigit():
        idx = int(choice) - 1
        if 0 <= idx < len(options):
            return options[idx].action
        return ""

    if action and action in {opt.action for opt in options}:
        return action

    return ""


def proc_label_from_action(action: str) -> str:
    return PROC_LABEL_BY_ACTION.get(str(action or "").strip(), "")
