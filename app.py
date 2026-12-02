"""
Webhook do WhatsApp (via Twilio) para o Bot de Transporte Escolar.

Variáveis de ambiente (veja .env.example):
  SENHA_ADM           senha pra virar administrador (obrigatória p/ ter admin)
  TWILIO_AUTH_TOKEN   se definido, valida a assinatura das requisições do Twilio
  DATA_FILE           caminho do arquivo de dados (padrão: data.json)
  FUSO_HORARIO        padrão: America/Sao_Paulo
  PORT                padrão: 5000
"""

import logging
import os

from dotenv import load_dotenv
from flask import Flask, abort, request
from twilio.request_validator import RequestValidator
from twilio.twiml.messaging_response import MessagingResponse

load_dotenv()

from bot import Bot  # noqa: E402  (depois do load_dotenv por causa do FUSO_HORARIO)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("bot-transporte")

app = Flask(__name__)

bot = Bot(
    caminho_dados=os.environ.get("DATA_FILE", "data.json"),
    senha_adm=os.environ.get("SENHA_ADM"),
)

TWILIO_AUTH_TOKEN = os.environ.get("TWILIO_AUTH_TOKEN")
validator = RequestValidator(TWILIO_AUTH_TOKEN) if TWILIO_AUTH_TOKEN else None

if not os.environ.get("SENHA_ADM"):
    log.warning("SENHA_ADM não definida: ninguém conseguirá se cadastrar como administrador.")
if not validator:
    log.warning("TWILIO_AUTH_TOKEN não definido: requisições NÃO estão sendo validadas.")


def _requisicao_do_twilio() -> bool:
    if not validator:
        return True
    # atrás de proxy (ngrok, Render, etc.) a URL pública chega em https
    url = request.url
    if request.headers.get("X-Forwarded-Proto") == "https":
        url = url.replace("http://", "https://", 1)
    assinatura = request.headers.get("X-Twilio-Signature", "")
    return validator.validate(url, request.form, assinatura)


@app.route("/whatsapp", methods=["POST"])
def whatsapp():
    if not _requisicao_do_twilio():
        log.warning("Requisição com assinatura inválida recusada.")
        abort(403)

    numero = request.form.get("From", "")
    nome_perfil = request.form.get("ProfileName", "")
    texto = request.form.get("Body", "")

    if not numero:
        abort(400)

    resposta_texto = bot.processar(numero, nome_perfil, texto)

    resposta = MessagingResponse()
    resposta.message(resposta_texto)
    return str(resposta), 200, {"Content-Type": "application/xml"}


@app.route("/", methods=["GET"])
def saude():
    return "ok"


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=os.environ.get("FLASK_DEBUG") == "1",
    )
