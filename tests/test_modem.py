"""Cliente do modem."""

from aiohttp import ClientSession, DummyCookieJar
import pytest

from custom_components.claro_fibra.modem import (
    ErroConexao,
    LoginBloqueado,
    Modem,
    ModemOcupado,
    RespostaInvalida,
    SenhaRecusada,
    SessaoPerdida,
    _json,
    _objetos_js,
    le_internet,
)


@pytest.fixture
async def modem(servidor):
    async with ClientSession(cookie_jar=DummyCookieJar()) as http:
        yield Modem(http, servidor.endereco, "dono", "senha")


async def test_leitura_completa(modem) -> None:
    leitura = await modem.le()
    assert leitura.sistema.mac == "2c:94:52:00:00:00"
    assert (leitura.fibra.rx_dbm, leitura.fibra.tx_dbm) == (-17.24, 2.35)
    assert leitura.fibra.com_luz
    assert leitura.fibra.registrado
    assert leitura.internet.conectada
    assert leitura.internet.ipv4 == "100.74.0.1"
    assert leitura.internet.cgnat
    assert leitura.internet.ipv6 == "2001:db8::2"
    assert leitura.internet.dns == ("192.0.2.8", "192.0.2.9")
    assert (leitura.wifi_24, leitura.wifi_5) == (True, False)


@pytest.mark.parametrize("escapados", ['"', '"{}[]:,.-'])
async def test_resposta_escapada_por_inteiro(modem, servidor, escapados) -> None:
    """Achado de 23/12/2026: o login funcionou e a leitura falhou no formato."""
    servidor.escapa = lambda texto: "".join(
        f"\\x{ord(c):02x}" if c in escapados else c for c in texto
    )
    leitura = await modem.le()
    assert leitura.fibra.rx_dbm == -17.24
    assert leitura.internet.ipv6 == "2001:db8::2"


async def test_aparelhos_juntam_as_duas_listas(modem) -> None:
    aparelhos = (await modem.le()).aparelhos
    assert len(aparelhos) == 4
    lampada = aparelhos["20:f1:b2:00:00:01"]
    assert (lampada.ip, lampada.sinal, lampada.ruido) == ("198.51.100.79", -37, -83)
    assert aparelhos["00:f6:20:00:00:03"].nome == "Mini,]"
    servidor = aparelhos["00:e0:4c:00:00:04"]
    assert (servidor.nome, servidor.rede, servidor.porta) == (
        "servidor café",
        "cabo",
        "LAN3",
    )
    assert (servidor.sinal, servidor.tx_mbps) == (None, 1000)


async def test_sinal_zero_e_ausencia_de_medida(modem, servidor) -> None:
    servidor.topologia = servidor.topologia.replace('"-54"', '"0"')
    google = (await modem.le()).aparelhos["00:f6:20:00:00:03"]
    assert google.rede == "5G"
    assert google.sinal is None


def test_lista_vazia_nao_vira_queda() -> None:
    """Achado de 23/12/2026: a internet aparecia desligada com a conexão no ar."""
    with pytest.raises(RespostaInvalida):
        le_internet({"result": 0})


async def test_reaproveita_a_sessao_e_sai(modem, servidor) -> None:
    await modem.le()
    await modem.le()
    assert servidor.logins == 1
    await modem.sai()
    assert servidor.sid is None
    assert not modem.conectado


async def test_senha_errada_tenta_uma_vez(modem, servidor) -> None:
    servidor.senha = "outra"
    with pytest.raises(SenhaRecusada):
        await modem.le()
    assert servidor.logins == 1


async def test_bloqueado_nem_tenta(modem, servidor) -> None:
    servidor.erros, servidor.bloqueio = 3, 50
    with pytest.raises(LoginBloqueado):
        await modem.le()
    assert servidor.logins == 0


async def test_ocupado_nao_culpa_a_senha(modem, servidor) -> None:
    servidor.ocupado = True
    with pytest.raises(ModemOcupado):
        await modem.le()


async def test_sessao_tomada_por_outro(modem, servidor) -> None:
    await modem.le()
    servidor.sid = "outro"
    with pytest.raises(SessaoPerdida):
        await modem.le()
    assert not modem.conectado


async def test_modem_fora_do_ar(modem, servidor) -> None:
    await servidor.no_ar.close()
    with pytest.raises(ErroConexao):
        await modem.le()


def test_formato_desconhecido() -> None:
    with pytest.raises(RespostaInvalida):
        _json("")
    with pytest.raises(RespostaInvalida) as erro:
        _json('<b a="Segredo123">', "pagina.asp")
    assert "pagina.asp" in str(erro.value)
    assert "Segredo" not in str(erro.value)
    assert "123" not in str(erro.value)
    with pytest.raises(RespostaInvalida):
        _objetos_js("<html>", "USERDevice")
