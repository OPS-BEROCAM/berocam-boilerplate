"""language_detection.py — helper autocontenido (UN SOLO FICHERO) para determinar <LANG_TAG> (ISO 639-1)
a partir de un mensaje o de un histórico de mensajes, con reglas deterministas.

Características:
- Normalización determinista.
- Saludos canónicos (exact match tras normalización) -> hard override.
- Hard override por scripts Unicode fuertes: árabe (ar), cirílico (ru), kana (ja), hanzi (zh).
- Rechazo de mensajes no informativos (ok, emojis, etc.) y de textos sin letras.
- Integración langid.py con:
  - longitud mínima
  - umbral de score por longitud
  - margen contra el 2º candidato
- Restricción a lista cerrada de idiomas permitidos.
- API:
  - determine_language(text, ...) -> LanguageDecision (por mensaje)
  - determine_language_from_history(history, ...) -> HistoryLanguageDecision (por histórico)

Dependencia:
- pip install langid
"""

from __future__ import annotations

from dataclasses import dataclass
import re
import unicodedata
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple, Literal

import langid
from app.utils.logger import logger


# =============================================================================
# CONFIG
# =============================================================================

# Lista cerrada por defecto (ajústala a tu runtime)
DEFAULT_ALLOWED_LANGS = {
    # Europeos frecuentes
    "es", "en", "fr", "pt", "it", "de", "da", "sv",
    # Otros scripts fuertes
    "ru", "zh", "ja", "ar",
}

# Saludos canónicos (hard override) por EXACT MATCH después de normalización.
# Manténlos deliberadamente cortos y específicos.
CANONICAL_GREETINGS: Dict[str, set[str]] = {
    "en": {
        "hi", "hi there", "hello", "hey", "hey there", "greetings",
        "good morning", "good afternoon", "good evening", "good day",
    },
    "es": {
        "hola", "hola buenas", "buenas", "saludos",
        "buenos dias", "buenos días", "buen dia", "buen día",
        "buenas tardes", "buenas noches",
        "que tal", "qué tal",
    },
    "fr": {"salut", "bonjour", "bonsoir", "coucou", "allo", "allô"},
    "pt": {
        "ola", "olá", "oi", "saudações",
        "bom dia", "boa tarde", "boa noite",
    },
    "it": {"ciao", "salve", "buongiorno", "buon giorno", "buonasera", "buona sera"},
    "de": {
        "hallo", "guten tag", "guten morgen", "guten abend",
        "servus", "moin", "gruss", "gruess dich", "grüß dich",
    },
    "da": {"hej", "hejsa", "goddag", "god morgen", "godmorgen", "god aften", "godaften"},
    "sv": {"hej", "hejsan", "hallå", "tjenare", "god morgon", "god kväll", "god dag"},
    "ru": {
        "привет", "приветик", "здравствуйте", "здравствуй",
        "добрый день", "доброе утро", "добрый вечер",
    },
    "ar": {
        "مرحبا", "أهلا", "اهلا", "أهلاً", "اهلاً", "يا هلا",
        "السلام عليكم", "السلام عليكم ورحمة الله", "السلام عليكم ورحمة الله وبركاته",
    },
    "ja": {"こんにちは", "おはよう", "おはようございます", "こんばんは", "やあ", "もしもし", "はじめまして"},
    "zh": {"你好", "您好", "早上好", "早安", "上午好", "下午好", "晚上好", "嗨", "哈喽", "你好啊"},
}

# Mensajes exactos NO informativos (tras normalización).
NON_INFORMATIVE_EXACT = {
    "", "ok", "okay", "vale", "gracias", "thanks", "thx",
    "si", "sí", "no", "yes", "nope", "yep",
    "👍", "👌",
}

# Gates para langid (heurísticos robustos)
MIN_LEN_FOR_LANGID = 12

SCORE_THRESHOLDS: List[Tuple[int, int, float]] = [
    (12, 25, 1.5),
    (26, 60, 3.0),
    (61, 10_000, 5.0),
]

MARGIN_THRESHOLDS: List[Tuple[int, int, float]] = [
    (12, 25, 1.2),
    (26, 10_000, 0.8),
]

LANG_TRACE_TOPIC = "lang_detect"


# =============================================================================
# TYPES
# =============================================================================

Role = Literal["user", "assistant", "system", "tool"]


@dataclass(frozen=True)
class ChatMessage:
    role: Role
    content: str


@dataclass(frozen=True)
class LanguageDecision:
    lang: str
    decided_by: str  # "canonical_greeting" | "strong_script" | "langid" | "fallback"
    is_informative: bool
    norm_text: str
    details: Dict[str, Any]


@dataclass(frozen=True)
class HistoryLanguageDecision:
    lang: str
    decided_by: str  # "history" | "absence_total_in_history"
    source_index: Optional[int]
    source_role: Optional[Role]
    source_decision: Optional[LanguageDecision]
    details: Dict[str, Any]


# =============================================================================
# NORMALIZATION & UTILITIES
# =============================================================================

_WHITESPACE_RE = re.compile(r"\s+", re.UNICODE)

_STRIP_EDGE_PUNCT = "!?¿¡。！？،,.؛:()[]{}\"'“”‘’`~"
_SPLIT_PUNCT_RE = re.compile(rf"[{re.escape(_STRIP_EDGE_PUNCT)}]+", re.UNICODE)
_CATALOG_LITERAL_RE = re.compile(r"^[A-Za-zÀ-ÿ0-9][A-Za-zÀ-ÿ0-9 /_\-]{0,60}$", re.UNICODE)


def normalize_text(s: str) -> str:
    """
    Normalización determinista:
    - Unicode NFKC
    - lower
    - trim
    - strip de puntuación común en bordes
    - colapsa espacios internos
    """
    if s is None:
        return ""
    s = unicodedata.normalize("NFKC", s)
    s = s.strip().lower()
    s = s.strip(_STRIP_EDGE_PUNCT)
    s = _WHITESPACE_RE.sub(" ", s).strip()
    return s


def contains_letterlike_chars(s: str) -> bool:
    """True si hay letras Unicode (categoria 'L*')."""
    for ch in s:
        if unicodedata.category(ch).startswith("L"):
            return True
    return False


def looks_like_catalog_literal(raw_text: str) -> bool:
    """
    Detecta literales de catálogo cortos (p.ej. "COLCHON TWIN" o "colchon twin").
    Estos textos suelen ser selección de opción, no cambio de idioma.
    """
    s = unicodedata.normalize("NFKC", raw_text or "").strip()
    if not s or not _CATALOG_LITERAL_RE.fullmatch(s):
        return False
    # Si parece frase (puntuación de oración), no lo tratamos como literal de catálogo.
    if any(ch in s for ch in ".?!,;:"):
        return False

    tokens = [t.lower() for t in re.split(r"[ /_\-]+", s) if t]
    if not (1 <= len(tokens) <= 6):
        return False
    if any(len(t) <= 1 for t in tokens):
        return False

    return any(any(ch.isalpha() for ch in token) for token in tokens)


def canonical_greeting_lang(norm: str) -> Optional[str]:
    """
    Devuelve lang si el texto (ya normalizado) es un saludo canónico.

    Acepta:
    - Exact match (p.ej. "hello")
    - Composición de varios saludos separados por puntuación (p.ej. "hi, good afternoon")
      siempre que TODAS las partes coincidan con saludos del mismo idioma.
    """
    for lang, greetings in CANONICAL_GREETINGS.items():
        if norm in greetings:
            return lang

    # "Hi, good afternoon." => ["hi", "good afternoon"].
    parts = [p.strip() for p in _SPLIT_PUNCT_RE.split(norm) if p.strip()]
    if len(parts) >= 2:
        for lang, greetings in CANONICAL_GREETINGS.items():
            if all(p in greetings for p in parts):
                return lang
    return None


def canonical_greeting_prefix_lang(norm: str) -> Optional[str]:
    """
    Devuelve lang si el texto empieza por un saludo canónico y luego
    continúa con separador natural (espacio/puntuación), ej:
    "buenas, quiero..." -> es.
    """
    if not norm:
        return None

    valid_sep = set(" ,;:.!?¡¿-")
    for lang, greetings in CANONICAL_GREETINGS.items():
        for g in greetings:
            if not g:
                continue
            if norm == g:
                return lang
            if norm.startswith(g):
                idx = len(g)
                if idx < len(norm) and norm[idx] in valid_sep:
                    return lang

    return None


def detect_strong_script_lang(norm: str) -> Optional[str]:
    """
    Hard override por scripts.
    Orden importa:
    - Kana => ja (para no confundir kanji con zh)
    - Árabe => ar
    - Cirílico => ru
    - Han => zh
    """
    for ch in norm:
        cp = ord(ch)

        # Hiragana
        if 0x3040 <= cp <= 0x309F:
            return "ja"
        # Katakana (+ Katakana Phonetic Extensions)
        if 0x30A0 <= cp <= 0x30FF or 0x31F0 <= cp <= 0x31FF:
            return "ja"

        # Arabic blocks
        if (0x0600 <= cp <= 0x06FF) or (0x0750 <= cp <= 0x077F) or (0x08A0 <= cp <= 0x08FF):
            return "ar"

        # Cyrillic blocks
        if (0x0400 <= cp <= 0x04FF) or (0x0500 <= cp <= 0x052F) or (0x2DE0 <= cp <= 0x2DFF) or (0xA640 <= cp <= 0xA69F):
            return "ru"

        # Han (CJK Unified Ideographs + Ext A)
        if (0x4E00 <= cp <= 0x9FFF) or (0x3400 <= cp <= 0x4DBF):
            return "zh"

    return None


def _threshold_for_length(length: int, bands: List[Tuple[int, int, float]]) -> float:
    for mn, mx, val in bands:
        if mn <= length <= mx:
            return val
    return bands[-1][2]


def _langid_top2(norm: str) -> Tuple[Tuple[str, float], Tuple[str, float]]:
    ranked = langid.rank(norm)
    if not ranked:
        return (("und", float("-inf")), ("und", float("-inf")))
    top1 = ranked[0]
    top2 = ranked[1] if len(ranked) > 1 else ("und", float("-inf"))
    return top1, top2


def _preview(text: Any, max_chars: int = 180) -> str:
    s = str(text or "")
    s = _WHITESPACE_RE.sub(" ", s).strip()
    if len(s) > max_chars:
        return s[:max_chars] + "..."
    return s


def _log_lang(event: str, **data: Any) -> None:
    try:
        logger.debug(
            "[lang_detect] %s %s",
            event,
            data,
            extra={"topic": LANG_TRACE_TOPIC, "pretty": True},
        )
    except Exception:
        pass


# =============================================================================
# CORE: SINGLE MESSAGE
# =============================================================================

def determine_language(
    text: str,
    *,
    allowed_langs: Iterable[str] = DEFAULT_ALLOWED_LANGS,
    fallback_lang: str = "en",
) -> LanguageDecision:
    """
    Determina idioma para un único texto.

    Orden:
    1) Normaliza
    2) Saludo canónico exact-match -> si permitido
    3) Script fuerte -> si permitido
    4) No informativo / sin letras -> fallback (no informativo)
    5) length < MIN_LEN_FOR_LANGID -> fallback (no informativo)
    6) langid.rank + score gate + margin gate + allowed -> aceptado
    7) fallback
    """
    allowed = set(allowed_langs)
    norm = normalize_text(text)
    length = len(norm)
    _log_lang(
        "determine_language.start",
        text=_preview(text),
        norm=_preview(norm),
        length=length,
        fallback_lang=fallback_lang,
        allowed_langs=sorted(allowed),
    )

    # 2) Canonical greetings
    cg = canonical_greeting_lang(norm)
    if cg and cg in allowed:
        _log_lang(
            "determine_language.match",
            reason="canonical_greeting",
            lang=cg,
            norm=_preview(norm),
        )
        return LanguageDecision(
            lang=cg,
            decided_by="canonical_greeting",
            is_informative=True,
            norm_text=norm,
            details={"length": length, "canonical": cg},
        )

    # 2b) Canonical greeting al inicio del texto (saludo + contenido)
    cgp = canonical_greeting_prefix_lang(norm)
    if cgp and cgp in allowed:
        _log_lang(
            "determine_language.match",
            reason="canonical_greeting_prefix",
            lang=cgp,
            norm=_preview(norm),
        )
        return LanguageDecision(
            lang=cgp,
            decided_by="canonical_greeting",
            is_informative=True,
            norm_text=norm,
            details={"length": length, "canonical_prefix": cgp},
        )

    # 3) Strong script override
    ss = detect_strong_script_lang(norm)
    if ss and ss in allowed:
        _log_lang(
            "determine_language.match",
            reason="strong_script",
            lang=ss,
            norm=_preview(norm),
        )
        return LanguageDecision(
            lang=ss,
            decided_by="strong_script",
            is_informative=True,
            norm_text=norm,
            details={"length": length, "strong_script": ss},
        )

    # 4) Non-informative, no letters, o literal de catálogo
    is_catalog_literal = looks_like_catalog_literal(text)
    if norm in NON_INFORMATIVE_EXACT or not contains_letterlike_chars(norm) or is_catalog_literal:
        reason = "catalog_literal" if is_catalog_literal else "non_informative_or_no_letters"
        _log_lang(
            "determine_language.fallback",
            reason=reason,
            lang=fallback_lang,
            norm=_preview(norm),
        )
        return LanguageDecision(
            lang=fallback_lang,
            decided_by="fallback",
            is_informative=False,
            norm_text=norm,
            details={"length": length, "reason": reason},
        )

    # 5) Too short for langid
    if length < MIN_LEN_FOR_LANGID:
        _log_lang(
            "determine_language.fallback",
            reason="too_short_for_langid",
            lang=fallback_lang,
            length=length,
            min_len=MIN_LEN_FOR_LANGID,
            norm=_preview(norm),
        )
        return LanguageDecision(
            lang=fallback_lang,
            decided_by="fallback",
            is_informative=False,
            norm_text=norm,
            details={"length": length, "reason": "too_short_for_langid"},
        )

    # 6) langid + gates
    ranked = langid.rank(norm) or []
    if not ranked:
        details = {
            "length": length,
            "reason": "langid_empty",
        }
        _log_lang(
            "determine_language.fallback",
            lang=fallback_lang,
            norm=_preview(norm),
            **details,
        )
        return LanguageDecision(
            lang=fallback_lang,
            decided_by="fallback",
            is_informative=False,
            norm_text=norm,
            details=details,
        )

    (l1, s1) = ranked[0]
    (l2, s2) = ranked[1] if len(ranked) > 1 else ("und", float("-inf"))
    min_score = _threshold_for_length(length, SCORE_THRESHOLDS)
    min_margin = _threshold_for_length(length, MARGIN_THRESHOLDS)
    margin = s1 - s2

    details = {
        "length": length,
        "langid_top1": l1,
        "langid_score1": s1,
        "langid_top2": l2,
        "langid_score2": s2,
        "min_score": min_score,
        "min_margin": min_margin,
        "margin": margin,
    }
    _log_lang(
        "determine_language.langid_eval",
        norm=_preview(norm),
        **details,
    )

    # langid.rank devuelve log-scores (normalmente negativos). En esa escala
    # el umbral absoluto min_score (positivo) no es comparable y bloquearía
    # detecciones correctas. Para log-scores usamos margen + idioma permitido.
    is_log_score_scale = (s1 <= 0.0) and (s2 <= 0.0)
    score_ok = True if is_log_score_scale else (s1 >= min_score)

    details["is_log_score_scale"] = is_log_score_scale
    details["score_ok"] = score_ok

    top1_allowed = l1 in allowed
    top1_confident = score_ok and (margin >= min_margin)
    details["top1_allowed"] = top1_allowed
    details["top1_confident"] = top1_confident

    if top1_allowed and top1_confident:
        _log_lang(
            "determine_language.match",
            reason="langid",
            lang=l1,
            norm=_preview(norm),
        )
        return LanguageDecision(
            lang=l1,
            decided_by="langid",
            is_informative=True,
            norm_text=norm,
            details=details,
        )

    # Solo buscamos candidatos alternativos si top1 NO está permitido.
    # Si top1 está permitido pero no es confiable, hacemos fallback.
    if not top1_allowed:
        # Caso típico de textos cortos ambiguos: top1 fuera de catálogo y top2
        # permitido casi empatado con top1. Priorizamos top2 para evitar saltos
        # espurios a candidatos lejanos (p. ej., francés en frases en español).
        if (l2 in allowed) and score_ok and (margin <= min_margin):
            details["candidate_rank"] = 2
            details["candidate_lang"] = l2
            details["candidate_score"] = s2
            details["candidate_margin_vs_top1"] = margin
            details["candidate_score_ok"] = score_ok
            details["candidate_strategy"] = "top2_near_tie_with_unallowed_top1"
            _log_lang(
                "determine_language.match",
                reason="langid_top2_near_tie_with_unallowed_top1",
                lang=l2,
                norm=_preview(norm),
                candidate_rank=2,
            )
            return LanguageDecision(
                lang=l2,
                decided_by="langid",
                is_informative=True,
                norm_text=norm,
                details=details,
            )

        max_candidates = min(len(ranked), 8)
        for idx in range(1, max_candidates):
            cand_lang, cand_score = ranked[idx]
            next_score = ranked[idx + 1][1] if (idx + 1) < len(ranked) else float("-inf")
            cand_margin = cand_score - next_score
            cand_score_ok = True if is_log_score_scale else (cand_score >= min_score)

            if (cand_lang in allowed) and cand_score_ok and (cand_margin >= min_margin):
                details["candidate_rank"] = idx + 1
                details["candidate_lang"] = cand_lang
                details["candidate_score"] = cand_score
                details["candidate_margin"] = cand_margin
                details["candidate_score_ok"] = cand_score_ok
                _log_lang(
                    "determine_language.match",
                    reason="langid_candidate_not_allowed_top1",
                    lang=cand_lang,
                    norm=_preview(norm),
                    candidate_rank=idx + 1,
                )
                return LanguageDecision(
                    lang=cand_lang,
                    decided_by="langid",
                    is_informative=True,
                    norm_text=norm,
                    details=details,
                )

    details["reason"] = "langid_rejected_or_not_allowed"
    _log_lang(
        "determine_language.fallback",
        lang=fallback_lang,
        norm=_preview(norm),
        **details,
    )
    return LanguageDecision(
        lang=fallback_lang,
        decided_by="fallback",
        is_informative=False,
        norm_text=norm,
        details=details,
    )


# =============================================================================
# CORE: HISTORY
# =============================================================================

def determine_language_from_history(
    history: Sequence[ChatMessage],
    *,
    allowed_langs: Iterable[str] = DEFAULT_ALLOWED_LANGS,
    fallback_lang: str = "es",
    roles_to_consider: Tuple[Role, ...] = ("user",),
) -> HistoryLanguageDecision:
    """
    Determina idioma final recorriendo el historial desde el final hacia atrás.

    Regla:
    - El idioma se fija por el PRIMER mensaje "informativo" encontrado (monótono).
    - Si no existe ninguno -> fallback_lang con decided_by=absence_total_in_history.
    """
    allowed = set(allowed_langs)
    _log_lang(
        "determine_language_from_history.start",
        history_len=len(history or []),
        fallback_lang=fallback_lang,
        roles_to_consider=roles_to_consider,
        allowed_langs=sorted(allowed),
    )

    for idx in range(len(history) - 1, -1, -1):
        msg = history[idx]
        if msg.role not in roles_to_consider:
            continue

        _log_lang(
            "determine_language_from_history.eval_message",
            idx=idx,
            role=msg.role,
            content=_preview(msg.content),
        )
        d = determine_language(msg.content, allowed_langs=allowed, fallback_lang=fallback_lang)
        if d.is_informative:
            _log_lang(
                "determine_language_from_history.selected",
                idx=idx,
                role=msg.role,
                lang=d.lang,
                decided_by=d.decided_by,
                details=d.details,
            )
            return HistoryLanguageDecision(
                lang=d.lang,
                decided_by="history",
                source_index=idx,
                source_role=msg.role,
                source_decision=d,
                details={
                    "roles_to_consider": roles_to_consider,
                    "matched": True,
                    "matched_decided_by": d.decided_by,
                },
            )
        _log_lang(
            "determine_language_from_history.skip_non_informative",
            idx=idx,
            role=msg.role,
            lang=d.lang,
            decided_by=d.decided_by,
            details=d.details,
        )

    _log_lang(
        "determine_language_from_history.fallback_absence",
        lang=fallback_lang,
    )
    return HistoryLanguageDecision(
        lang=fallback_lang,
        decided_by="absence_total_in_history",
        source_index=None,
        source_role=None,
        source_decision=None,
        details={
            "roles_to_consider": roles_to_consider,
            "matched": False,
            "reason": "no_informative_messages_in_history",
        },
    )


# =============================================================================
# OPTIONAL: CONVENIENCE WRAPPERS
# =============================================================================

def determine_lang_tag(
    *,
    last_user_text: str,
    history: Optional[Sequence[ChatMessage]] = None,
    allowed_langs: Iterable[str] = DEFAULT_ALLOWED_LANGS,
    fallback_lang: str = "es",
) -> HistoryLanguageDecision:
    """
    Wrapper típico de runtime:
    - Si se pasa history, decide por histórico.
    - Si no, decide por last_user_text como histórico de 1.
    """
    if history is None:
        history = [ChatMessage(role="user", content=last_user_text)]
    _log_lang(
        "determine_lang_tag.start",
        history_len=len(history),
        last_user_text=_preview(last_user_text),
        fallback_lang=fallback_lang,
    )
    decision = determine_language_from_history(
        history,
        allowed_langs=allowed_langs,
        fallback_lang=fallback_lang,
        roles_to_consider=("user",),
    )
    _log_lang(
        "determine_lang_tag.result",
        lang=decision.lang,
        decided_by=decision.decided_by,
        source_index=decision.source_index,
        source_role=decision.source_role,
        source_decision=(
            {
                "lang": decision.source_decision.lang,
                "decided_by": decision.source_decision.decided_by,
                "details": decision.source_decision.details,
            }
            if decision.source_decision
            else None
        ),
    )
    return decision
