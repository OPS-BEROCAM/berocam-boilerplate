from app.graph.utils.language_detection import (
    DEFAULT_ALLOWED_LANGS,
    determine_language,
)


def test_determine_language_canonical_greeting_hola() -> None:
    d = determine_language("Hola", fallback_lang="en")
    assert d.lang == "es"
    assert d.decided_by == "canonical_greeting"
    assert d.is_informative is True


def test_determine_language_strong_script_ja() -> None:
    d = determine_language("こんにちは", allowed_langs={"ja", "en"}, fallback_lang="en")
    assert d.lang == "ja"
    assert d.decided_by == "strong_script"
    assert d.is_informative is True


def test_determine_language_ok_is_non_informative_and_fallback() -> None:
    d = determine_language("ok", fallback_lang="es")
    assert d.lang == "es"
    assert d.decided_by == "fallback"
    assert d.is_informative is False


def test_determine_language_mixed_text_no_exception_and_allowed_lang() -> None:
    text = "sure. avenida de méxico, 225 , building name torre azul, apto 3b."
    d = determine_language(text, allowed_langs=DEFAULT_ALLOWED_LANGS, fallback_lang="es")
    assert d.lang in DEFAULT_ALLOWED_LANGS
