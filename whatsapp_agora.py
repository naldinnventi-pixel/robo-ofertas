"""Manda o pacote do WhatsApp agora (ofertas das últimas 24h)."""
from datetime import datetime, timedelta
import bot, whatsapp
bot.carregar_env()
e = bot.ler_estado()
e["whatsapp_ultimo"] = (datetime.now(whatsapp.FUSO) - timedelta(hours=24)).isoformat()
bot.salvar_estado(e)
whatsapp.main()
