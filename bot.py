"""
Lógica do Bot de Transporte Escolar (independente do Twilio/Flask).

Fluxo do dia:
  - De manhã, cada colega avisa se VAI de ônibus (SIM / NAO).
  - À tarde/noite, avisa se VOLTA de ônibus ou de carona.
  - O administrador (motorista/responsável) vê com LISTA quem vai na ida
    e quem ele ainda precisa esperar na volta.

A lista zera sozinha quando o dia muda (fuso configurável).
"""

from __future__ import annotations

import hmac
import json
import os
import re
import tempfile
import threading
import unicodedata
from datetime import date, datetime
from zoneinfo import ZoneInfo

FUSO = ZoneInfo(os.environ.get("FUSO_HORARIO", "America/Sao_Paulo"))

_lock = threading.Lock()


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def hoje() -> str:
    return datetime.now(FUSO).date().isoformat()


def normalizar(texto: str) -> str:
    """Maiúsculas, sem acentos, sem pontuação e com espaços simples.

    Assim "Não", "nao!", "  NÃO " e "não." viram todos "NAO".
    """
    texto = unicodedata.normalize("NFKD", texto or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r"[^\w\s]", " ", texto)
    return " ".join(texto.upper().split())


# ---------------------------------------------------------------------------
# Persistência em JSON (escrita atômica)
# ---------------------------------------------------------------------------

class Armazenamento:
    def __init__(self, caminho: str):
        self.caminho = caminho

    def carregar(self, dia: str) -> dict:
        if os.path.exists(self.caminho):
            with open(self.caminho, "r", encoding="utf-8") as f:
                dados = json.load(f)
        else:
            dados = {}
        dados.setdefault("usuarios", {})
        dados.setdefault("admins", [])
        # virada de dia: zera a lista automaticamente
        if dados.get("dia") != dia:
            for u in dados["usuarios"].values():
                u["ida"] = None
                u["volta"] = None
            dados["dia"] = dia
        return dados

    def salvar(self, dados: dict) -> None:
        pasta = os.path.dirname(os.path.abspath(self.caminho))
        os.makedirs(pasta, exist_ok=True)
        # grava num arquivo temporário e troca de uma vez, pra nunca
        # deixar o data.json pela metade se o processo cair no meio
        fd, tmp = tempfile.mkstemp(dir=pasta, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(dados, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.caminho)
        except BaseException:
            if os.path.exists(tmp):
                os.remove(tmp)
            raise


# ---------------------------------------------------------------------------
# Comandos
# ---------------------------------------------------------------------------

CMD_VAI = {"SIM", "S", "VOU", "ONIBUS SIM", "VOU DE ONIBUS"}
CMD_NAO_VAI = {"NAO", "N", "NAO VOU", "ONIBUS NAO"}
CMD_VOLTA_ONIBUS = {"VOLTA ONIBUS", "VOLTO ONIBUS", "VOLTO DE ONIBUS", "VOLTA DE ONIBUS"}
CMD_VOLTA_CARONA = {"CARONA", "VOLTA CARONA", "VOLTO CARONA", "VOLTO DE CARONA", "VOLTA DE CARONA"}
CMD_STATUS = {"STATUS", "MEU STATUS"}
CMD_AJUDA = {"AJUDA", "MENU", "COMANDOS", "OI", "OLA", "HELP"}

AJUDA = (
    "🚌 *Bot do Transporte* — comandos:\n"
    "*SIM* — vou de ônibus hoje\n"
    "*NAO* — não vou de ônibus hoje\n"
    "*VOLTA ONIBUS* — volto de ônibus\n"
    "*VOLTA CARONA* — volto de carona\n"
    "*STATUS* — ver o que eu marquei hoje\n"
    "\n"
    "Administrador:\n"
    "*LISTA* — ver ida e quem falta buscar\n"
    "*RESETAR DIA* — zerar a lista\n"
    "*CADASTRAR ADM <senha>* / *SAIR ADM*"
)


def _precisa_esperar_volta(u: dict) -> bool:
    """Motorista espera na volta quem disse que volta de ônibus, ou quem
    foi de ônibus e ainda não avisou que vai de carona."""
    if u.get("volta") == "onibus":
        return True
    return u.get("ida") is True and u.get("volta") != "carona"


def _status(u: dict) -> str:
    ida = {True: "vai de ônibus 🚌", False: "não vai de ônibus", None: "não avisou"}[u.get("ida")]
    volta = {"onibus": "de ônibus 🚌", "carona": "de carona 🚗", None: "não avisou"}[u.get("volta")]
    return f"Hoje, {u['nome']}:\n• Ida: {ida}\n• Volta: {volta}"


def _lista(usuarios: dict) -> str:
    def nomes(filtro):
        return sorted((u["nome"] for u in usuarios.values() if filtro(u)), key=str.casefold)

    ida = nomes(lambda u: u.get("ida") is True)
    volta = nomes(_precisa_esperar_volta)
    carona = nomes(lambda u: u.get("volta") == "carona")

    def bloco(titulo, itens, vazio):
        corpo = "\n".join(f"- {n}" for n in itens) if itens else vazio
        return f"{titulo} ({len(itens)}):\n{corpo}"

    return "\n\n".join([
        bloco("🚌 *Ida*", ida, "ninguém marcou"),
        bloco("⏳ *Volta — esperar/buscar*", volta, "ninguém pendente"),
        bloco("🚗 *Volta de carona*", carona, "ninguém"),
    ])


class Bot:
    def __init__(self, caminho_dados: str = "data.json", senha_adm: str | None = None,
                 relogio=hoje):
        self.armazenamento = Armazenamento(caminho_dados)
        self.senha_adm = senha_adm
        self.relogio = relogio

    def _senha_ok(self, senha: str) -> bool:
        if not self.senha_adm:
            return False  # sem senha configurada, ninguém vira admin
        return hmac.compare_digest(senha.encode(), self.senha_adm.encode())

    def processar(self, numero: str, nome_perfil: str, texto_original: str) -> str:
        with _lock:
            dados = self.armazenamento.carregar(self.relogio())
            resposta = self._processar(dados, numero, nome_perfil, texto_original)
            self.armazenamento.salvar(dados)
            return resposta

    def _processar(self, dados, numero, nome_perfil, texto_original) -> str:
        usuarios = dados["usuarios"]
        admins = dados["admins"]
        nome = (nome_perfil or "").strip() or "colega"

        u = usuarios.setdefault(numero, {"nome": nome, "ida": None, "volta": None})
        u["nome"] = nome
        eh_admin = numero in admins
        cmd = normalizar(texto_original)

        # ----- administração -----
        if cmd.startswith("CADASTRAR ADM"):
            # a senha vem do texto ORIGINAL (respeita maiúsculas/minúsculas)
            partes = (texto_original or "").split()
            senha = partes[2] if len(partes) >= 3 else ""
            if self._senha_ok(senha):
                if not eh_admin:
                    admins.append(numero)
                return "Pronto! Esse número agora é administrador. Envie *LISTA* pra ver a lista."
            return "Senha incorreta. Envie: CADASTRAR ADM <senha>"

        if cmd == "SAIR ADM":
            if eh_admin:
                admins.remove(numero)
                return "Ok, você não é mais administrador."
            return "Você não é administrador."

        if cmd == "LISTA":
            if not eh_admin:
                return "Só administradores podem ver a lista. Envie CADASTRAR ADM <senha>."
            return _lista(usuarios)

        if cmd in ("RESETAR DIA", "RESETAR"):
            if not eh_admin:
                return "Só administradores podem reiniciar o dia."
            for outro in usuarios.values():
                outro["ida"] = None
                outro["volta"] = None
            return "Lista reiniciada pra um novo dia. ✅"

        # ----- ida -----
        if cmd in CMD_VAI:
            u["ida"] = True
            return f"Beleza, {nome}! Você está na lista de quem vai de ônibus hoje. 🚌"

        if cmd in CMD_NAO_VAI:
            u["ida"] = False
            if u["volta"] == "onibus":
                return f"Ok, {nome}, anotei que você não vai de ônibus — mas continua na lista da volta."
            return f"Ok, {nome}, você não vai de ônibus hoje."

        # ----- volta -----
        if cmd in CMD_VOLTA_CARONA:
            u["volta"] = "carona"
            return "Anotado! Você volta de carona hoje — seu nome saiu da lista do motorista. 🚗"

        if cmd in CMD_VOLTA_ONIBUS:
            u["volta"] = "onibus"
            return "Beleza, você está na lista de quem o motorista precisa esperar na volta. 🚌"

        # ----- outros -----
        if cmd in CMD_STATUS:
            return _status(u)

        if cmd in CMD_AJUDA:
            return AJUDA

        return "Não entendi 🤔\n\n" + AJUDA
