import json
import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import assinantes
import bot
import cofre

TOPICOS = {"placas": "Placas de Vídeo", "processadores": "Processadores", "casa": "Casa"}

def msg(uid, text, kind="private"):
    return {"from": {"id": uid}, "chat": {"id": uid, "type": kind}, "text": text}

def callback(uid, data, kind="private"):
    return {"id": "cb1", "from": {"id": uid}, "data": data,
            "message": {"message_id": 10, "chat": {"id": uid, "type": kind}}}


class AlertasTest(unittest.TestCase):
    @patch("bot.tg")
    def test_opt_in_modelo_limites_e_remove(self, tg):
        estado = {}
        assinantes.mensagem(msg(5, "/start"), estado, TOPICOS)
        self.assertEqual(estado["assinantes"], {})
        assinantes.mensagem(msg(5, "/seguir RTX-4060"), estado, TOPICOS)
        p = estado["assinantes"]["5"]
        self.assertEqual(p["termos"], ["rtx 4060"])
        self.assertTrue(assinantes.combina({"titulo": "Placa RTX 4060 Ti"}, "placas", p))
        self.assertFalse(assinantes.combina({"titulo": "RTX 40600"}, "placas", p))
        self.assertFalse(assinantes.combina({"titulo": "RTX 4070"}, "placas", p))
        assinantes.mensagem(msg(5, "/remover rtx 4060"), estado, TOPICOS)
        self.assertNotIn("5", estado["assinantes"])

    @patch("bot.tg")
    def test_migra_categorias_e_preferencias(self, tg):
        estado = {"assinantes": {"5": ["placas"]}}
        assinantes.mensagem(msg(5, "/seguir Ryzen 5 5600"), estado, TOPICOS)
        assinantes.mensagem(msg(5, "/silenciar"), estado, TOPICOS)
        p = estado["assinantes"]["5"]
        self.assertEqual(p["categorias"], ["placas"])
        self.assertTrue(p["silencioso"])
        self.assertTrue(assinantes.combina({"titulo": "Ryzen 5 5600"}, "processadores", p))
        self.assertTrue(assinantes.combina({"titulo": "RX 7600"}, "placas", p))
        assinantes.mensagem(msg(5, "/parar"), estado, TOPICOS)
        self.assertEqual(estado["assinantes"], {})

    @patch("bot.tg")
    def test_ignora_callback_e_comando_fora_privado(self, tg):
        estado = {}
        assinantes.callback(callback(9, "sub:*", "group"), estado, TOPICOS)
        assinantes.mensagem(msg(9, "/seguir SSD", "group"), estado, TOPICOS)
        tg.assert_not_called()
        self.assertEqual(estado, {})

    @patch("bot.tg")
    def test_callback_e_seguir_desativa_quero_tudo(self, tg):
        estado = {}
        assinantes.callback(callback(9, "sub:*"), estado, TOPICOS)
        assinantes.mensagem(msg(9, "/seguir air-fryer"), estado, TOPICOS)
        p = estado["assinantes"]["9"]
        self.assertEqual(p["categorias"], [])
        self.assertTrue(assinantes.combina({"titulo": "Air Fryer 4 L"}, "casa", p))
        self.assertFalse(assinantes.combina({"titulo": "Panela"}, "casa", p))
        assinantes.callback(callback(9, "sub:stop"), estado, TOPICOS)
        self.assertEqual(estado["assinantes"], {})

    @patch("assinantes.time.sleep")
    @patch("bot.tg")
    def test_copia_apenas_um_alerta_por_interessado(self, tg, sleep):
        estado = {"assinantes": {
            "5": {"categorias": ["placas"], "termos": ["rtx 4060"], "silencioso": True},
            "6": ["*"], "7": ["casa"], "8": {"termos": ["rtx 4070"]},
        }}
        n = assinantes.avisar({"titulo": "RTX 4060"}, "placas", estado, origem=(-100, 22))
        self.assertEqual(n, 2)
        self.assertEqual([c.args[1]["chat_id"] for c in tg.call_args_list], [5, 6])
        self.assertEqual([c.args[1]["disable_notification"] for c in tg.call_args_list], ["true", "false"])
        self.assertTrue(all(c.args[0] == "copyMessage" for c in tg.call_args_list))

    @patch("assinantes.time.sleep")
    @patch("bot.tg")
    def test_bloqueio_remove_assinante(self, tg, sleep):
        tg.side_effect = HTTPError("https://example.invalid", 403, "blocked", {}, None)
        estado = {"assinantes": {"5": ["casa"]}}
        self.assertEqual(assinantes.avisar({"titulo": "Panela"}, "casa", estado, (-1, 2)), 0)
        self.assertEqual(estado["assinantes"], {})

    @patch("assinantes.time.sleep")
    @patch("bot.tg")
    def test_limite_429_reagenda_e_respeita_cancelamento(self, tg, sleep):
        estado = {"assinantes": {"5": ["casa"], "6": ["casa"]}}
        tg.side_effect = HTTPError("https://example.invalid", 429, "rate limited", {}, None)
        self.assertEqual(assinantes.avisar({"titulo": "Panela"}, "casa", estado, (-1, 2)), 0)
        self.assertEqual(len(estado["alertas_pendentes"]), 2)
        tg.side_effect = None
        assinantes.mensagem(msg(6, "/parar"), estado, TOPICOS)
        self.assertEqual(len(estado["alertas_pendentes"]), 1)
        tg.reset_mock()
        self.assertEqual(assinantes.processar_pendentes(estado), 1)
        self.assertEqual(estado["alertas_pendentes"], [])
        self.assertEqual(tg.call_args.args[1]["chat_id"], 5)

    @patch("bot.tg")
    @patch.dict(os.environ, {"FOTO_REAL": "0"})
    def test_grupo_silencioso_foto_e_texto_privado(self, tg):
        oferta = {"titulo": "Produto", "preco_por": "100", "link_afiliado": "https://mercadolivre.com/sec/exemplo",
                  "imagem_url": "https://example.invalid/foto.jpg"}
        bot.enviar(oferta, -100, 7)
        self.assertEqual(tg.call_args.args[0], "sendPhoto")
        self.assertEqual(tg.call_args.args[1]["disable_notification"], "true")
        bot.enviar({**oferta, "imagem_url": ""}, -100, None)
        self.assertEqual(tg.call_args.args[0], "sendMessage")
        self.assertEqual(tg.call_args.args[1]["disable_notification"], "true")
        bot.enviar({**oferta, "imagem_url": ""}, 5, None, silencioso=False)
        self.assertEqual(tg.call_args.args[1]["disable_notification"], "false")

    @patch.dict(os.environ, {"TELEGRAM_TOKEN": "test-fake-token"})
    def test_preferencias_cifradas(self):
        estado = {"assinantes": {"856253921": {"categorias": ["placas"], "termos": ["rtx 4060"]}},
                  "alertas_pendentes": [{"uid": "856253921", "titulo": "rtx 4060"}]}
        fechado = cofre.fechar(estado)
        self.assertNotIn("assinantes", fechado)
        self.assertNotIn("alertas_pendentes", fechado)
        self.assertNotIn("856253921", json.dumps(fechado))
        self.assertNotIn("rtx 4060", json.dumps(fechado))
        self.assertEqual(cofre.abrir(fechado), estado)

    @patch("bot.tg")
    @patch.dict(os.environ, {"TELEGRAM_DONO": ""})
    def test_primeiro_assinante_nao_vira_dono(self, tg):
        tg.side_effect = [{"username": "teste"}, [{"update_id": 1, "message": msg(5, "/seguir RTX 4060")}], None]
        estado = {}
        self.assertEqual(bot.ler_atualizacoes(estado, [], TOPICOS), 0)
        self.assertNotIn("dono", estado)
        self.assertEqual(estado["assinantes"]["5"]["termos"], ["rtx 4060"])

if __name__ == "__main__":
    unittest.main()
