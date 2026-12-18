import os
import tempfile
import unittest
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


class LayoutTests(unittest.TestCase):
    def test_wrapping_obeys_max_lines(self):
        from PIL import Image, ImageDraw
        draw = ImageDraw.Draw(Image.new("RGB", (1080, 1920)))
        lines = ratec_editor._wrap(draw, "Título grande que precisa caber na tela", ratec_editor.font(48), 250, 2)
        self.assertLessEqual(len(lines), 2)
        self.assertTrue(lines[-1].endswith("…") or len(lines) == 1)


class SceneTests(unittest.TestCase):
    def test_intro_scene_uses_vertical_canvas(self):
        scene = ratec_editor._intro("Oferta de teste", "Shopee", None)
        self.assertEqual(scene.size, (1080, 1920))


class RenderSmokeTests(unittest.TestCase):
    # CI keeps this rendered sample as a short-lived artifact for visual review.
    def test_generates_a_real_mp4_without_external_services(self):
        persistent_output = os.environ.get("RATEC_SMOKE_OUTPUT")
        if persistent_output:
            output = Path(persistent_output)
            output.parent.mkdir(parents=True, exist_ok=True)
            self._assert_render(output)
        else:
            with tempfile.TemporaryDirectory() as folder:
                self._assert_render(Path(folder) / "sample.mp4")

    def _assert_render(self, output):
        result = ratec_editor.render_offer(
            {"title": "Produto de teste RATEC", "price": "49,90", "store": "Loja teste"},
            output,
        )
        self.assertEqual(result, output.resolve())
        self.assertTrue(output.is_file())
        self.assertGreater(output.stat().st_size, 20_000)


if __name__ == "__main__":
    unittest.main()
