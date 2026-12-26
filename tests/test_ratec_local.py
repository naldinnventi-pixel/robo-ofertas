import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from ratec_editor import _local_photo
from ratec_local import roteiro, ferramentas, mixar, inspecionar


class LocalTests(unittest.TestCase):
    def test_roteiro_preco_decimal(self):
        s = roteiro({"titulo": "Ryzen 5 5600", "preco_por": "799,90"})
        self.assertIn("799 reais e 90 centavos", s)
        self.assertIn("Ryzen 5 5600", s)
        with self.assertRaises(ValueError):
            roteiro({"titulo": "Produto", "price": "inválido"})

    def test_foto_local(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "foto.png"
            Image.new("RGB", (900, 900)).save(f)
            img = _local_photo(f)
            self.assertLessEqual(img.width, 820)
            self.assertLessEqual(img.height, 760)
            f.write_text("arquivo inválido")
            with self.assertRaises(ValueError):
                _local_photo(f)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg completo ausente")
    def test_mixagem_real(self):
        ffmpeg, ffprobe = ferramentas()
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            video, voz, trilha, out = [tmp / f for f in ("v.mp4", "voz.wav", "trilha.wav", "out.mp4")]
            def gerar(*args):
                subprocess.run([ffmpeg, "-v", "error", "-y", *map(str,args)], check=True, timeout=45)
            gerar("-f", "lavfi", "-i", "color=black:s=1080x1920:r=30:d=2", "-c:v", "libx264",
                  "-preset", "ultrafast", "-pix_fmt", "yuv420p", video)
            gerar("-f", "lavfi", "-i", "sine=frequency=440:duration=1", voz)
            gerar("-f", "lavfi", "-i", "sine=frequency=220:duration=0.4", trilha)
            mixar(ffmpeg, ffprobe, video, voz, trilha, out)
            duration, streams = inspecionar(ffprobe, out)
            self.assertAlmostEqual(duration, 2, delta=0.12)
            self.assertTrue(any(s["codec_type"] == "audio" and s["codec_name"] == "aac" for s in streams))
            self.assertTrue(any(s["codec_type"] == "video" and s["width"] == 1080 and s["height"] == 1920 for s in streams))

if __name__ == "__main__":
    unittest.main()
