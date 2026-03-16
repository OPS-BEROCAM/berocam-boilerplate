import unittest

from whatsapp_renderer import render_whatsapp


class TestWhatsAppRenderer(unittest.TestCase):
    def test_bold(self) -> None:
        self.assertEqual(render_whatsapp("**Hola**"), ["*Hola*"])

    def test_italic_markdown(self) -> None:
        self.assertEqual(render_whatsapp("*Hola*"), ["_Hola_"])

    def test_italic_whatsapp_kept(self) -> None:
        self.assertEqual(render_whatsapp("_Hola_"), ["_Hola_"])

    def test_strikethrough(self) -> None:
        self.assertEqual(render_whatsapp("~~Hola~~"), ["~Hola~"])

    def test_bullets(self) -> None:
        self.assertEqual(render_whatsapp("- a\n- b"), ["• a\n• b"])

    def test_numbered_list(self) -> None:
        self.assertEqual(render_whatsapp("1. a\n2) b"), ["1. a\n2. b"])

    def test_numbered_bold_list_preserves_line_breaks(self) -> None:
        src = (
            "1. **Limpieza General Básica**\n"
            "2. **Limpieza Profunda**\n"
            "3. **Limpieza Frecuente**"
        )
        self.assertEqual(
            render_whatsapp(src),
            ["1. *Limpieza General Básica*\n2. *Limpieza Profunda*\n3. *Limpieza Frecuente*"],
        )

    def test_numbered_markdown_list_collapses_double_newlines(self) -> None:
        src = (
            "1. **Limpieza General Básica**\n\n"
            "2. **Limpieza Profunda**\n\n"
            "3. **Limpieza Frecuente**"
        )
        self.assertEqual(
            render_whatsapp(src),
            ["1. *Limpieza General Básica*\n2. *Limpieza Profunda*\n3. *Limpieza Frecuente*"],
        )

    def test_header(self) -> None:
        self.assertEqual(render_whatsapp("# Titulo\ntexto"), ["Titulo\ntexto"])

    def test_links(self) -> None:
        self.assertEqual(
            render_whatsapp("[web](https://example.com)"),
            ["web (https://example.com)"],
        )

    def test_fenced_code(self) -> None:
        src = "```\nprint('x')\n```"
        self.assertEqual(render_whatsapp(src), ["`print('x')`"])

    def test_split(self) -> None:
        text = "a" * 25
        parts = render_whatsapp(text, max_len=10, keep_multiple_messages=True)
        self.assertGreater(len(parts), 1)
        self.assertTrue(all(len(p) <= 10 for p in parts))

    def test_inline_markdown_list_is_expanded(self) -> None:
        src = (
            "Detalles: - **Servicio:** Limpieza - **Opción:** Básica - **Total:** RD$ 2675"
        )
        self.assertEqual(
            render_whatsapp(src),
            ["Detalles:\n• *Servicio:* Limpieza\n• *Opción:* Básica\n• *Total:* RD$ 2675"],
        )

    def test_math_asterisks_are_not_italicized(self) -> None:
        src = "Total calculado: ((75 * 31) + (max(2 - 1, 0) * 350))"
        self.assertEqual(render_whatsapp(src), [src])


if __name__ == "__main__":
    unittest.main()
