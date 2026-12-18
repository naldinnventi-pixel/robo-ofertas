import os
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import ratec_editor


class MoneyTests(unittest.TestCase):
    def test_brazilian_price(self):
        self.assertEqual(ratec_editor.money("1.299,90"), "R$ 1.299,90")

    def test_float_price(self):
        self.assertEqual(ratec_editor.money(89.9), "R$ 89,90")

    def test_invalid_and_negative_prices(self):
        self.assertEqual(ratec_editor.money("não é preço"), "")
        self.assertEqual(ratec_editor.money(-1), "")

    def test_missing_title_rejected_before_render(self):
        with self.assertRaises(ValueError):
            ratec_editor.render_offer({"price": "10,00"}, "unused.mp4")

    def test_accepts_existing_tiktok_offer_field_names(self):
        with patch("ratec_editor._download", return_value=None), patch(
            "ratec_editor._ffmpeg", side_effect=RuntimeError("render reached")
        ):
            with self.assertRaisesRegex(RuntimeError, "render reached"):
                ratec_editor.render_offer(
                    {"titulo": "Oferta do bot", "preco": 49.90, "imagem": "https://example.com/p.jpg"},
                    "unused.mp4",
                )

    def test_rejects_unknown_style_before_render(self):
        with self.assertRaisesRegex(ValueError, "Estilo inválido"):
            ratec_editor.render_offer(
                {"title": "Oferta", "price": "49,90", "style": "desconhecido"},
                "unused.mp4",
            )

    def test_exposes_three_distinct_pacing_presets(self):
        self.assertEqual(set(ratec_editor.STYLE_PRESETS), {"standard", "impact", "calm"})
        self.assertLess(
            sum(ratec_editor.STYLE_PRESETS["impact"]["durations"]),
            sum(ratec_editor.STYLE_PRESETS["standard"]["durations"]),
        )
        self.assertGreater(
            sum(ratec_editor.STYLE_PRESETS["calm"]["durations"]),
            sum(ratec_editor.STYLE_PRESETS["standard"]["durations"]),
        )


class LayoutTests(unittest.TestCase):
    def test_long_unbroken_title_never_exceeds_width(self):
        from PIL import Image, ImageDraw
        draw = ImageDraw.Draw(Image.new("RGB", (1080, 1920)))
        fnt = ratec_editor.font(72)
        lines = ratec_editor._wrap(draw, "X"*80, fnt, 900, 3)
        self.assertLessEqual(len(lines),3)
        self.assertTrue(all(draw.textbbox((0,0),line,font=fnt)[2]<=900 for line in lines))
        self.assertTrue(lines[-1].endswith("…"))

    def test_wrapping_obeys_max_lines(self):
        from PIL import Image, ImageDraw
        draw = ImageDraw.Draw(Image.new("RGB", (1080, 1920)))
        lines = ratec_editor._wrap(draw, "Título grande que precisa caber na tela", ratec_editor.font(48), 250, 2)
        self.assertLessEqual(len(lines), 2)
        self.assertTrue(lines[-1].endswith("…") or len(lines) == 1)


class ImageUrlSafetyTests(unittest.TestCase):
    def test_rejects_http_and_nonstandard_ports(self):
        self.assertFalse(ratec_editor._validate_image_url("http://example.com/photo.jpg"))
        self.assertFalse(ratec_editor._validate_image_url("https://example.com:8443/photo.jpg"))

    def test_rejects_local_hosts(self):
        self.assertFalse(ratec_editor._validate_image_url("https://localhost/photo.jpg"))
        self.assertFalse(ratec_editor._validate_image_url("https://127.0.0.1/photo.jpg"))

    @patch("ratec_editor.socket.getaddrinfo")
    def test_rejects_domains_resolving_to_private_networks(self, resolver):
        resolver.return_value = [(None, None, None, None, ("192.168.1.10", 443))]
        self.assertFalse(ratec_editor._validate_image_url("https://images.example/photo.jpg"))

    @patch("ratec_editor.socket.getaddrinfo")
    def test_accepts_public_https_host(self, resolver):
        resolver.return_value = [(None, None, None, None, ("93.184.216.34", 443))]
        self.assertTrue(ratec_editor._validate_image_url("https://images.example/photo.jpg"))


class SceneTests(unittest.TestCase):
    def test_intro_scene_uses_vertical_canvas(self):
        scene = ratec_editor._intro("Oferta de teste", "Shopee", None)
        self.assertEqual(scene.size, (1080, 1920))


class RenderSmokeTests(unittest.TestCase):
    # CI keeps this rendered sample as a short-lived artifact for visual review.
    def test_generates_real_mp4s_for_all_styles_without_external_services(self):
        persistent_output = os.environ.get("RATEC_SMOKE_OUTPUT")
        if persistent_output:
            base = Path(persistent_output)
            base.parent.mkdir(parents=True, exist_ok=True)
            for style in ratec_editor.STYLE_PRESETS:
                output = base if style == "standard" else base.with_name("ratec_editor_" + style + ".mp4")
                self._assert_render(output, style)
        else:
            with tempfile.TemporaryDirectory() as folder:
                self._assert_render(Path(folder) / "sample.mp4", "standard")

    def _assert_render(self, output, style):
        result = ratec_editor.render_offer(
            {"title": "Produto de teste RATEC", "price": "49,90", "old_price": "69,90", "discount": 28,
             "store": "Loja teste", "hook": {"standard":"product","impact":"price","calm":"saving"}[style]},
            output,
            style=style,
        )
        self.assertEqual(result, output.resolve())
        self.assertTrue(output.is_file())
        self.assertGreater(output.stat().st_size, 20_000)


if __name__ == "__main__":
    unittest.main()
