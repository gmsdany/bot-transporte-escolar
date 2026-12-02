import pytest

from bot import Bot, normalizar

ANA = "whatsapp:+5511900000001"
BIA = "whatsapp:+5511900000002"
ADM = "whatsapp:+5511900000099"


@pytest.fixture
def relogio():
    estado = {"dia": "2026-12-01"}

    def agora():
        return estado["dia"]

    agora.estado = estado
    return agora


@pytest.fixture
def bot(tmp_path, relogio):
    b = Bot(str(tmp_path / "data.json"), senha_adm="Segredo123", relogio=relogio)
    b.processar(ADM, "Motorista", "CADASTRAR ADM Segredo123")
    return b


def test_normalizar_tira_acentos_e_pontuacao():
    assert normalizar("  Não!! ") == "NAO"
    assert normalizar("volta ônibus.") == "VOLTA ONIBUS"


def test_senha_respeita_maiusculas(tmp_path):
    b = Bot(str(tmp_path / "d.json"), senha_adm="Segredo123")
    assert "incorreta" in b.processar(ANA, "Ana", "CADASTRAR ADM segredo123")
    assert "administrador" in b.processar(ANA, "Ana", "cadastrar adm Segredo123")


def test_sem_senha_configurada_ninguem_vira_admin(tmp_path):
    b = Bot(str(tmp_path / "d.json"), senha_adm=None)
    assert "incorreta" in b.processar(ANA, "Ana", "CADASTRAR ADM ")
    assert "Só administradores" in b.processar(ANA, "Ana", "LISTA")


def test_fluxo_do_dia(bot):
    bot.processar(ANA, "Ana", "sim")
    bot.processar(BIA, "Bia", "Sim")
    lista = bot.processar(ADM, "Motorista", "lista")
    assert "*Ida* (2)" in lista
    assert "esperar/buscar* (2)" in lista

    bot.processar(BIA, "Bia", "volta de carona")
    lista = bot.processar(ADM, "Motorista", "LISTA")
    assert "esperar/buscar* (1):\n- Ana" in lista
    assert "carona* (1):\n- Bia" in lista


def test_volta_onibus_sem_ter_ido(bot):
    bot.processar(ANA, "Ana", "não")
    bot.processar(ANA, "Ana", "volta ônibus")
    lista = bot.processar(ADM, "Motorista", "LISTA")
    assert "*Ida* (0)" in lista
    assert "esperar/buscar* (1):\n- Ana" in lista


def test_lista_so_para_admin(bot):
    assert "Só administradores" in bot.processar(ANA, "Ana", "LISTA")


def test_virada_de_dia_zera_lista(bot, relogio):
    bot.processar(ANA, "Ana", "SIM")
    relogio.estado["dia"] = "2026-12-02"
    lista = bot.processar(ADM, "Motorista", "LISTA")
    assert "*Ida* (0)" in lista
    # admin continua admin no dia seguinte
    assert "Só administradores" not in lista


def test_status(bot):
    bot.processar(ANA, "Ana", "SIM")
    status = bot.processar(ANA, "Ana", "status")
    assert "vai de ônibus" in status
    assert "Volta: não avisou" in status


def test_comando_desconhecido_mostra_ajuda(bot):
    assert "Não entendi" in bot.processar(ANA, "Ana", "bom dia")


def test_sair_adm(bot):
    bot.processar(ADM, "Motorista", "SAIR ADM")
    assert "Só administradores" in bot.processar(ADM, "Motorista", "LISTA")
