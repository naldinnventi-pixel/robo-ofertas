import tempfile
import unittest
from pathlib import Path
import ratec_desktop as app


class DesktopTests(unittest.TestCase):
    def test_price_br(self):
        self.assertEqual(str(app.parse_price("R$ 1.249,90")), "1249.90")
        for value in ("", "NaN", "Infinity", "-1", "0", "0,001", "1e100"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    app.parse_price(value)

    def test_offer_no_fabricated_discount(self):
        data = app.payload("Produto", "49,90", "Loja")
        self.assertNotIn("discount", data)
        self.assertNotIn("old_price", data)
        self.assertEqual(data["price"], "49.90")
        self.assertEqual(data["hook"], "product")

    def test_discount_computed(self):
        data = app.payload("Produto", "75", "Loja", "100", hook="saving")
        self.assertEqual(data["discount"], "25")
        with self.assertRaises(ValueError):
            app.payload("Produto", "100", "Loja", "100")

    def test_validation(self):
        for kwargs in ({"title": ""}, {"store": ""}, {"narration": "a" * 351}, {"hook": "other"}):
            fields = dict(title="P", price="10", store="L")
            fields.update(kwargs)
            with self.assertRaises(ValueError):
                app.payload(**fields)

    def test_runtime_required(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(RuntimeError):
                app.ensure_runtime(Path(folder))

    def test_source_file_check(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ok.jpg"
            path.write_bytes(b"test")
            self.assertEqual(app.local_file(path, {".jpg"}), path.resolve())
            with self.assertRaises(ValueError):
                app.local_file(path, {".mp4"})


if __name__ == "__main__":
    unittest.main()
