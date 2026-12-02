# 🚌 Bot de Transporte Escolar (WhatsApp)

Bot de WhatsApp (via [Twilio](https://www.twilio.com/whatsapp)) para organizar quem vai e volta de ônibus escolar.

- **De manhã**, cada colega avisa se vai de ônibus.
- **À tarde/noite**, avisa se volta de ônibus ou de carona.
- **O motorista/responsável** (administrador) manda `LISTA` e vê quem vai na ida e quem ainda precisa esperar na volta.
- A lista **zera sozinha** quando o dia muda.

## Comandos

| Mensagem | O que faz |
|---|---|
| `SIM` | vou de ônibus hoje |
| `NAO` | não vou de ônibus hoje |
| `VOLTA ONIBUS` | volto de ônibus (entra na lista da volta) |
| `VOLTA CARONA` | volto de carona (sai da lista da volta) |
| `STATUS` | mostra o que você marcou hoje |
| `AJUDA` | lista os comandos |
| `LISTA` | *(admin)* ida, quem falta buscar e quem volta de carona |
| `RESETAR DIA` | *(admin)* zera a lista manualmente |
| `CADASTRAR ADM <senha>` | vira administrador |
| `SAIR ADM` | deixa de ser administrador |

Acentos, maiúsculas e pontuação não importam: `não`, `Nao!` e `NÃO` funcionam igual.

## Como rodar

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   |   Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # e edite SENHA_ADM / TWILIO_AUTH_TOKEN
python app.py
```

Para o Twilio alcançar sua máquina, exponha a porta (ex.: `ngrok http 5000`) e, no
[Sandbox do WhatsApp](https://console.twilio.com/us1/develop/sms/try-it-out/whatsapp-learn),
configure **"When a message comes in"** para `https://SEU-ENDERECO/whatsapp` (método POST).

Em produção (Linux): `gunicorn -w 1 -b 0.0.0.0:$PORT app:app`
(use **1 worker**, já que os dados ficam num arquivo JSON local).

## Testes

```bash
pip install pytest
pytest
```

## Segurança

- A senha de admin vem da variável `SENHA_ADM` — sem ela, ninguém vira admin.
- Com `TWILIO_AUTH_TOKEN` definido, o bot só aceita requisições assinadas pelo Twilio.
- `data.json` (que guarda os números de telefone) e `.env` estão no `.gitignore`.
