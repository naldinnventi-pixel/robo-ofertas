import os
import shutil
import unittest

from ratec_local_check import diagnostico, verificar_video


class DiagnosticoTests(unittest.TestCase):
    def setUp(self):
        self.streams = [
            {"codec_type": "video", "codec_name": "h264", "width": 1080,
             "height": 1920, "avg_frame_rate": "30/1"},
            {"codec_type": "audio", "codec_name": "aac"},
        ]

    def test_aceita_formato_vertical(self):
        self.assertEqual(verificar_video(8, self.streams)["fps"], 30)

    def test_rejeita_formatos_invalidos(self):
        for campo, valor in (("width", 720), ("height", 1080),
                             ("codec_name", "vp9"), ("avg_frame_rate", "0/0"),
                             ("avg_frame_rate", "25/1")):
            with self.subTest(campo=campo):
                with self.assertRaisesRegex(ValueError, "formato_final_invalido"):
                    verificar_video(8, [dict(self.streams[0], **{campo: valor}), self.streams[1]])
        with self.assertRaises(ValueError):
            verificar_video(8, self.streams[:1])
        with self.assertRaises(ValueError):
            verificar_video(31, self.streams)

    def test_piper_sem_modelo(self):
        with self.assertRaisesRegex(ValueError, "piper_requer_executavel_e_modelo_local"):
            diagnostico("piper")

    @unittest.skipIf(os.name == "nt", "SAPI existe apenas no Windows")
    def test_sapi_em_linux(self):
        with self.assertRaisesRegex(ValueError, "sapi_requer_windows"):
            diagnostico("sapi")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                         "FFmpeg completo ausente")
    def test_worker_ponta_a_ponta_sem_contas(self):
        report = diagnostico("tom")
        self.assertEqual(report["status"], "aprovado")
        self.assertTrue(report["decodificacao_integral"])
        self.assertFalse(report["voz_portuguesa_testada"])
        self.assertFalse(report["publicacao"])
        self.assertGreater(report["tamanho_bytes"], 20_000)


if __name__ == "__main__":
    unittest.main()
