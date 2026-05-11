from app.graph.utils.classifier import _detect_requested_response_language


def test_detect_requested_response_language_spanish_request_for_english() -> None:
    assert _detect_requested_response_language("Respóndeme en inglés, por favor") == "en"


def test_detect_requested_response_language_bare_english_request() -> None:
    assert _detect_requested_response_language("english please") == "en"


def test_detect_requested_response_language_does_not_confuse_topic_with_request() -> None:
    assert _detect_requested_response_language("Necesito clases de inglés para mi hijo") is None
