from app.utils.whatsapp_renderer import render_whatsapp


def test_render_whatsapp_keeps_nested_list_without_extra_blank_lines() -> None:
    text = (
        "The quotation for the requested service has been successfully created. Here are the details:\n\n"
        "- **Service**: Basic General Cleaning\n"
        "- **Option**: For areas between 51 to 79 m²\n"
        "- **Parameters**:\n"
        "  - Total area: 75 m²\n"
        "  - Total bathrooms: 3\n"
        "  - Service date: February 24, 2026\n"
        "- **Base price calculated**: 3025 DOP\n"
        "- **Final total**: 3025 DOP\n"
    )

    rendered = render_whatsapp(text, keep_multiple_messages=False)[0]

    assert "\n• *Parameters*:\n• Total area: 75 m²" in rendered
    assert "\n• *Parameters*:\n\n• Total area: 75 m²" not in rendered


def test_render_whatsapp_expands_inline_list_markers() -> None:
    text = "Details: - **Service:** Basic - **Option:** 51 to 79 m² - **Total:** 3025 DOP"
    rendered = render_whatsapp(text, keep_multiple_messages=False)[0]

    assert "Details:" in rendered
    assert "• *Service:* Basic" in rendered
    assert "• *Option:* 51 to 79 m²" in rendered
    assert "• *Total:* 3025 DOP" in rendered


def test_render_whatsapp_collapses_double_newlines_in_numbered_markdown_list() -> None:
    text = (
        "1. **Primer punto**\n\n"
        "2. **Segundo punto**\n\n"
        "3. **Tercer punto**"
    )
    rendered = render_whatsapp(text, keep_multiple_messages=False)[0]

    assert "1. *Primer punto*\n2. *Segundo punto*\n3. *Tercer punto*" == rendered
