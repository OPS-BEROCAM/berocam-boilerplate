"""language_detection.py — helper autocontenido (UN SOLO FICHERO) para determinar <LANG_TAG> (ISO 639-1)
a partir de un mensaje o de un histórico de mensajes, con reglas deterministas.

Características:
- Normalización determinista.
- Saludos canónicos (exact match tras normalización) -> hard override.
- Hard override por scripts Unicode fuertes: árabe (ar), cirílico (ru), kana (ja), hanzi (zh).
- Rechazo de mensajes no informativos (ok, emojis, etc.) y de textos sin letras.
- Motor principal opcional CLD3 (pycld3 o gcld3) y fallback a langid.py.
- Gating por probabilidad (p1 y margen p1-p2) por longitud.
- Restricción a lista cerrada de idiomas permitidos.
- API:
  - determine_language(text, ...) -> LanguageDecision (por mensaje)
  - determine_language_from_history(history, ...) -> HistoryLanguageDecision (por histórico)

Dependencia:
- pip install langid
- pip install pycld3   (opcional)
- pip install gcld3    (opcional, alternativa a pycld3)
"""

from __future__ import annotations

from dataclasses import dataclass
import importlib
import math
import re
import threading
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

# Gates probabilísticos por longitud para modelos estadísticos (CLD3/langid).
MIN_LEN_FOR_MODEL = 12

PROB_THRESHOLDS: List[Tuple[int, int, float]] = [
    (12, 25, 0.75),
    (26, 60, 0.65),
    (61, 10_000, 0.55),
]

PROB_MARGIN_THRESHOLDS: List[Tuple[int, int, float]] = [
    (12, 25, 0.18),
    (26, 60, 0.10),
    (61, 10_000, 0.06),
]

LANG_TRACE_TOPIC = "lang_detect"


# =============================================================================
# OPTIONAL BACKEND: CLD3 (LAZY SINGLETON)
# =============================================================================

_CLD3 = None
_CLD3_LOCK = threading.Lock()
_CLD3_BACKEND: Optional[str] = None
_GCLD3_IDENTIFIER = None


def _get_cld3_module():
    global _CLD3, _CLD3_BACKEND
    if _CLD3 is False:
        return None
    if _CLD3 is not None:
        return _CLD3
    with _CLD3_LOCK:
        if _CLD3 is False:
            return None
        if _CLD3 is not None:
            return _CLD3
        try:
            _CLD3 = importlib.import_module("cld3")
            _CLD3_BACKEND = "cld3"
        except Exception:
            try:
                # Fallback compatible API (NNetLanguageIdentifier).
                _CLD3 = importlib.import_module("gcld3")
                _CLD3_BACKEND = "gcld3"
            except Exception:
                _CLD3 = False
                _CLD3_BACKEND = None
                return None
    return _CLD3


def _get_cld3_backend_name() -> str:
    if _get_cld3_module() is None:
        return "cld3"
    return _CLD3_BACKEND or "cld3"


def _get_gcld3_identifier(gcld3_module: Any):
    global _GCLD3_IDENTIFIER
    if _GCLD3_IDENTIFIER is False:
        return None
    if _GCLD3_IDENTIFIER is not None:
        return _GCLD3_IDENTIFIER
    with _CLD3_LOCK:
        if _GCLD3_IDENTIFIER is False:
            return None
        if _GCLD3_IDENTIFIER is not None:
            return _GCLD3_IDENTIFIER
        try:
            _GCLD3_IDENTIFIER = gcld3_module.NNetLanguageIdentifier(
                min_num_bytes=0,
                max_num_bytes=1000,
            )
        except Exception:
            _GCLD3_IDENTIFIER = False
            return None
    return _GCLD3_IDENTIFIER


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
    decided_by: str  # "canonical_greeting" | "strong_script" | "cld3" | "langid" | "fallback"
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
_ASCII_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+", re.UNICODE)
_ASCII_VOWEL_RUN_RE = re.compile(r"([aeiouy])\1+", re.UNICODE)
_ASCII_CONSONANT_RUN_RE = re.compile(r"([bcdfghjklmnpqrstvwxyz])\1{2,}", re.UNICODE)

LANGUAGE_NAME_ALIASES: Dict[str, Tuple[str, ...]] = {
    "es": ("espanol", "español", "castellano", "spanish"),
    "en": ("ingles", "inglés", "inges", "english", "anglais"),
    "fr": ("frances", "francés", "french", "francais", "français"),
}

LANGUAGE_SWITCH_CUE_TOKENS = {
    "answer", "cambia", "cambiar", "change", "contesta", "contestame",
    "ecris", "escribe", "escribeme", "habla", "hablame", "hable",
    "hables", "idioma", "lang", "language", "parle", "pon", "ponlo",
    "reply", "respond", "responde", "respondeme", "speak", "switch",
}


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


def normalize_ascii_text(s: str) -> str:
    if s is None:
        return ""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.lower().strip()
    s = _ASCII_NON_ALNUM_RE.sub(" ", s)
    s = _WHITESPACE_RE.sub(" ", s).strip()
    return s


def normalize_stretched_ascii_text(s: str) -> str:
    """
    Normaliza variantes alargadas de saludos latinos:
    - vowels/y repetidas -> 1
    - consonants repetidas 3+ -> 2
    Ej.: "hellooo" -> "hello", "holaaa" -> "hola", "heyyyy" -> "hey".
    """
    s = normalize_ascii_text(s)
    if not s:
        return ""
    s = _ASCII_VOWEL_RUN_RE.sub(r"\1", s)
    s = _ASCII_CONSONANT_RUN_RE.sub(r"\1\1", s)
    s = _WHITESPACE_RE.sub(" ", s).strip()
    return s


def detect_requested_language_switch(
    text: str,
    *,
    allowed_langs: Iterable[str] = DEFAULT_ALLOWED_LANGS,
) -> Optional[str]:
    norm_ascii = normalize_ascii_text(text)
    if not norm_ascii:
        return None

    allowed = {_normalize_lang_code(lang) for lang in allowed_langs}
    padded = f" {norm_ascii} "

    for lang, aliases in LANGUAGE_NAME_ALIASES.items():
        if lang not in allowed:
            continue
        for alias in aliases:
            alias_norm = normalize_ascii_text(alias)
            if not alias_norm:
                continue
            alias_phrase = f" {alias_norm} "
            if alias_phrase not in padded:
                continue

            for prep in (" a ", " al ", " en ", " in ", " to "):
                if f"{prep}{alias_norm} " in padded:
                    return lang

            if any(f" {cue} " in padded for cue in LANGUAGE_SWITCH_CUE_TOKENS):
                return lang

            if norm_ascii in {alias_norm, f"{alias_norm} please"}:
                return lang

    return None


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

    stretched_norm = normalize_stretched_ascii_text(norm)
    if stretched_norm:
        for lang, greetings in CANONICAL_GREETINGS.items():
            for g in greetings:
                if stretched_norm == normalize_stretched_ascii_text(g):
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

    stretched_norm = normalize_stretched_ascii_text(norm)
    if stretched_norm:
        for lang, greetings in CANONICAL_GREETINGS.items():
            for g in greetings:
                stretched_greeting = normalize_stretched_ascii_text(g)
                if not stretched_greeting:
                    continue
                if stretched_norm == stretched_greeting:
                    return lang
                if stretched_norm.startswith(stretched_greeting):
                    idx = len(stretched_greeting)
                    if idx < len(stretched_norm) and stretched_norm[idx] == " ":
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


def _normalize_lang_code(lang: Optional[str]) -> str:
    s = (lang or "").strip().lower()
    if not s:
        return ""
    s = s.replace("_", "-")
    return s.split("-", 1)[0]


def _softmax_from_log_scores(log_scores: Sequence[float]) -> List[float]:
    if not log_scores:
        return []
    mx = max(log_scores)
    exps = [math.exp(v - mx) for v in log_scores]
    den = sum(exps)
    if den <= 0.0:
        return [0.0 for _ in exps]
    return [v / den for v in exps]


def _dedupe_ranked_log_scores(ranked: Sequence[Tuple[str, float]]) -> List[Tuple[str, float]]:
    out: List[Tuple[str, float]] = []
    pos: Dict[str, int] = {}
    for lang, score in ranked:
        code = _normalize_lang_code(lang)
        if not code:
            continue
        try:
            score_f = float(score)
        except Exception:
            continue
        idx = pos.get(code)
        if idx is None:
            pos[code] = len(out)
            out.append((code, score_f))
        else:
            cur = out[idx][1]
            if score_f > cur:
                out[idx] = (code, score_f)
    return out


def _rank_with_cld3(norm: str, *, top_k: int = 3) -> List[Tuple[str, float]]:
    cld3 = _get_cld3_module()
    if cld3 is None:
        return []
    backend = _get_cld3_backend_name()

    ranked: List[Tuple[str, float]] = []

    if backend == "gcld3":
        identifier = _get_gcld3_identifier(cld3)
        if identifier is None:
            return []
        try:
            frequent = identifier.FindTopNMostFreqLangs(norm, top_k)
        except Exception:
            frequent = None

        if frequent:
            for it in frequent:
                lang = _normalize_lang_code(getattr(it, "language", None))
                prob = getattr(it, "probability", None)
                try:
                    prob_f = float(prob)
                except Exception:
                    continue
                prob_f = min(max(prob_f, 1e-12), 1.0)
                if lang:
                    ranked.append((lang, math.log(prob_f)))

        if ranked:
            return _dedupe_ranked_log_scores(ranked)

        try:
            one = identifier.FindLanguage(norm)
        except Exception:
            one = None

        if one is None:
            return []

        lang = _normalize_lang_code(getattr(one, "language", None))
        prob = getattr(one, "probability", None)
        try:
            prob_f = float(prob)
        except Exception:
            prob_f = 0.0
        prob_f = min(max(prob_f, 1e-12), 1.0)
        if not lang:
            return []
        return [(lang, math.log(prob_f))]

    try:
        frequent = cld3.get_frequent_languages(norm, top_k)
    except Exception:
        frequent = None

    if frequent:
        for it in frequent:
            lang = _normalize_lang_code(getattr(it, "language", None))
            prob = getattr(it, "probability", None)
            try:
                prob_f = float(prob)
            except Exception:
                continue
            prob_f = min(max(prob_f, 1e-12), 1.0)
            if lang:
                ranked.append((lang, math.log(prob_f)))

    if ranked:
        return _dedupe_ranked_log_scores(ranked)

    try:
        one = cld3.get_language(norm)
    except Exception:
        one = None

    if one is None:
        return []

    lang = _normalize_lang_code(getattr(one, "language", None))
    prob = getattr(one, "probability", None)
    try:
        prob_f = float(prob)
    except Exception:
        prob_f = 0.0
    prob_f = min(max(prob_f, 1e-12), 1.0)
    if not lang:
        return []
    return [(lang, math.log(prob_f))]


def _rank_with_langid(norm: str, *, top_k: int = 8) -> List[Tuple[str, float]]:
    ranked_raw = langid.rank(norm) or []
    ranked: List[Tuple[str, float]] = []
    for lang, score in ranked_raw[:top_k]:
        code = _normalize_lang_code(lang)
        try:
            score_f = float(score)
        except Exception:
            continue
        if code:
            ranked.append((code, score_f))
    return _dedupe_ranked_log_scores(ranked)


def _evaluate_backend_probabilistic(
    *,
    backend: str,
    norm: str,
    length: int,
    allowed: set[str],
    ranked_log_scores: Sequence[Tuple[str, float]],
    min_p1: float,
    min_dp: float,
) -> Tuple[Optional[str], Dict[str, Any]]:
    ranked = _dedupe_ranked_log_scores(ranked_log_scores)
    if not ranked:
        details = {
            "backend": backend,
            "length": length,
            "reason": f"{backend}_empty",
            "min_p1": min_p1,
            "min_dp": min_dp,
        }
        _log_lang("determine_language.model_eval", norm=_preview(norm), **details)
        return None, details

    langs = [lang for lang, _ in ranked]
    scores = [score for _, score in ranked]
    probs = _softmax_from_log_scores(scores)

    l1 = langs[0]
    p1 = probs[0] if probs else 0.0
    l2 = langs[1] if len(langs) > 1 else "und"
    p2 = probs[1] if len(probs) > 1 else 0.0
    dp = p1 - p2
    top1_allowed = l1 in allowed
    top1_confident = (p1 >= min_p1) and (dp >= min_dp)

    details: Dict[str, Any] = {
        "backend": backend,
        "length": length,
        "top1": l1,
        "p1": p1,
        "top2": l2,
        "p2": p2,
        "dp": dp,
        "min_p1": min_p1,
        "min_dp": min_dp,
        "top1_allowed": top1_allowed,
        "top1_confident": top1_confident,
    }
    _log_lang("determine_language.model_eval", norm=_preview(norm), **details)

    if top1_allowed and top1_confident:
        return l1, details

    if not top1_allowed:
        max_candidates = min(len(langs), 8)
        for idx in range(1, max_candidates):
            cand_lang = langs[idx]
            cand_p = probs[idx]
            next_p = probs[idx + 1] if (idx + 1) < len(probs) else 0.0
            cand_dp = cand_p - next_p
            cand_ok = (cand_p >= min_p1) and (cand_dp >= min_dp)
            if (cand_lang in allowed) and cand_ok:
                details["candidate_rank"] = idx + 1
                details["candidate_lang"] = cand_lang
                details["candidate_p"] = cand_p
                details["candidate_dp"] = cand_dp
                details["candidate_ok"] = cand_ok
                return cand_lang, details

    details["reason"] = f"{backend}_rejected_or_not_allowed"
    return None, details


def _preview(text: Any, max_chars: int = 180) -> str:
    s = str(text or "")
    s = _WHITESPACE_RE.sub(" ", s).strip()
    if len(s) > max_chars:
        return s[:max_chars] + "..."
    return s


def _log_lang(event: str, **data: Any) -> None:
    try:
        logger.info(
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
    2b) Saludo canónico prefijo -> si permitido
    3) Script fuerte -> si permitido
    4) No informativo / sin letras -> fallback (no informativo)
    5) length < MIN_LEN_FOR_MODEL -> fallback (no informativo)
    6) Evalúa CLD3 probabilístico (+ allowed)
    7) Evalúa langid probabilístico (+ allowed)
    8) Si AMBOS son confiables y coinciden -> aceptado
    9) fallback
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

    # 5) Too short for model backends
    if length < MIN_LEN_FOR_MODEL:
        _log_lang(
            "determine_language.fallback",
            reason="too_short_for_model",
            lang=fallback_lang,
            length=length,
            min_len=MIN_LEN_FOR_MODEL,
            norm=_preview(norm),
        )
        return LanguageDecision(
            lang=fallback_lang,
            decided_by="fallback",
            is_informative=False,
            norm_text=norm,
            details={"length": length, "reason": "too_short_for_model"},
        )

    min_p1 = _threshold_for_length(length, PROB_THRESHOLDS)
    min_dp = _threshold_for_length(length, PROB_MARGIN_THRESHOLDS)
    cld3_module = _get_cld3_module()
    cld3_backend = _get_cld3_backend_name()
    common_details: Dict[str, Any] = {
        "length": length,
        "min_p1": min_p1,
        "min_dp": min_dp,
        "model_order": [cld3_backend, "langid"],
    }

    # 6) CLD3 + probabilistic gates
    cld3_selected: Optional[str] = None
    cld3_details: Dict[str, Any] = {
        "backend": cld3_backend,
        "length": length,
        "reason": f"{cld3_backend}_unavailable",
        "min_p1": min_p1,
        "min_dp": min_dp,
    }
    cld3_ranked: List[Tuple[str, float]] = []
    if cld3_module is None:
        _log_lang("determine_language.model_unavailable", backend=cld3_backend, norm=_preview(norm))
    else:
        cld3_ranked = _rank_with_cld3(norm, top_k=3)
        cld3_selected, cld3_details = _evaluate_backend_probabilistic(
            backend=cld3_backend,
            norm=norm,
            length=length,
            allowed=allowed,
            ranked_log_scores=cld3_ranked,
            min_p1=min_p1,
            min_dp=min_dp,
        )

    # 7) langid + probabilistic gates
    langid_ranked = _rank_with_langid(norm, top_k=8)
    langid_selected, langid_details = _evaluate_backend_probabilistic(
        backend="langid",
        norm=norm,
        length=length,
        allowed=allowed,
        ranked_log_scores=langid_ranked,
        min_p1=min_p1,
        min_dp=min_dp,
    )

    # 8) consenso entre modelos (ambos confiables y mismo idioma)
    consensus_ok = (
        cld3_selected is not None
        and langid_selected is not None
        and cld3_selected == langid_selected
    )
    _log_lang(
        "determine_language.consensus_eval",
        norm=_preview(norm),
        cld3_backend=cld3_backend,
        cld3_selected=cld3_selected,
        langid_selected=langid_selected,
        consensus_ok=consensus_ok,
    )

    if consensus_ok:
        selected_lang = cld3_selected
        merged = dict(common_details)
        merged["consensus_required"] = True
        merged["consensus_ok"] = True
        merged["consensus_lang"] = selected_lang
        merged["cld3_eval"] = cld3_details
        merged["langid_eval"] = langid_details
        return LanguageDecision(
            lang=selected_lang,
            decided_by="cld3",
            is_informative=True,
            norm_text=norm,
            details=merged,
        )

    # 9) fallback
    details = dict(common_details)
    details["reason"] = "model_disagreement_or_unavailable_or_rejected"
    details["consensus_required"] = True
    details["consensus_ok"] = False
    details["cld3_available"] = cld3_module is not None
    details["cld3_backend"] = cld3_backend
    details["cld3_ranked_size"] = len(cld3_ranked)
    details["cld3_eval"] = cld3_details
    details["langid_ranked_size"] = len(langid_ranked)
    details["langid_eval"] = langid_details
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
