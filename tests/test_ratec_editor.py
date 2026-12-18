import unittest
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


if __name__ == "__main__":
    unittest.main()
