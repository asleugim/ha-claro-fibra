"""Integração dentro do Home Assistant."""

from datetime import timedelta
import json
from pathlib import Path

from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.const import CONF_PASSWORD, STATE_UNAVAILABLE
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.claro_fibra import binary_sensor, sensor
from custom_components.claro_fibra.const import DOMAIN
from custom_components.claro_fibra.diagnostics import (
    async_get_config_entry_diagnostics,
)

MAC = "2c:94:52:00:00:00"


def _estado(hass, plataforma, chave):
    ident = er.async_get(hass).async_get_entity_id(plataforma, DOMAIN, f"{MAC}_{chave}")
    assert ident, chave
    return hass.states.get(ident)


async def _passa(hass, freezer, segundos) -> None:
    # Em passos curtos, para o sinal de presença ocorrer entre as coletas como na vida real.
    while segundos > 0:
        passo = min(segundos, 21)
        segundos -= passo
        freezer.tick(timedelta(seconds=passo))
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)


@pytest.fixture
async def carregada(hass, entrada, servidor):
    assert await hass.config_entries.async_setup(entrada.entry_id)
    await hass.async_block_till_done()
    yield entrada
    if entrada.state is ConfigEntryState.LOADED:
        await hass.config_entries.async_unload(entrada.entry_id)


async def test_entidades(hass, carregada) -> None:
    assert _estado(hass, "sensor", "rx").state == "-17.24"
    assert _estado(hass, "sensor", "temperatura").state == "48.0"
    assert _estado(hass, "sensor", "aparelhos").state == "4"
    assert _estado(hass, "sensor", "aparelhos_24").state == "2"
    assert len(_estado(hass, "sensor", "aparelhos").attributes["aparelhos"]) == 4
    assert _estado(hass, "sensor", "coleta").state == "ativa"
    assert _estado(hass, "binary_sensor", "internet").state == "on"
    assert _estado(hass, "binary_sensor", "problema_fibra").state == "off"
    sinal = _estado(hass, "sensor", "sinal_20:f1:b2:00:00:01")
    assert sinal.state == "-37"
    # As duas lâmpadas se chamam "lwip0"; o fim do MAC as distingue.
    assert "00:01" in sinal.attributes["friendly_name"]


@pytest.mark.parametrize(
    ("campo", "valor"), [("RxPower", "-27.5"), ("RxPower", "-7.9"), ("LosStatus", "1")]
)
async def test_alerta_da_fibra(hass, entrada, servidor, campo, valor) -> None:
    servidor.optica[campo] = valor
    assert await hass.config_entries.async_setup(entrada.entry_id)
    await hass.async_block_till_done()
    assert _estado(hass, "binary_sensor", "problema_fibra").state == "on"
    await hass.config_entries.async_unload(entrada.entry_id)


async def test_cede_a_vez_a_quem_abre_a_pagina(hass, carregada, servidor, freezer) -> None:
    servidor.sid = "dono-na-pagina"
    await _passa(hass, freezer, 61)
    assert _estado(hass, "sensor", "coleta").state == "pausada"
    assert _estado(hass, "sensor", "rx").state == "-17.24"
    for _ in range(8):
        await _passa(hass, freezer, 61)
    assert servidor.sid == "dono-na-pagina"
    assert servidor.logins == 1
    for _ in range(3):
        await _passa(hass, freezer, 61)
    assert _estado(hass, "sensor", "coleta").state == "ativa"
    assert servidor.logins == 2


async def test_sessao_dura_varias_coletas(hass, carregada, servidor, freezer) -> None:
    """Achado de 23/12/2026: sem sinal de presença, a sessão caía a cada minuto."""
    antes = servidor.leituras
    for _ in range(10):
        await _passa(hass, freezer, 63)
        assert _estado(hass, "sensor", "coleta").state == "ativa"
    assert servidor.logins == 1
    assert servidor.leituras >= antes + 9


async def test_reinicio_do_modem_nao_pausa(hass, carregada, servidor, freezer, monkeypatch) -> None:
    modem = carregada.runtime_data.modem
    base = modem._base
    modem._base = "http://127.0.0.1:1"
    await _passa(hass, freezer, 61)
    assert _estado(hass, "sensor", "rx").state == STATE_UNAVAILABLE
    modem._base, servidor.sid, servidor.ligado_ha = base, None, 30
    antes = carregada.runtime_data.data.ligado_desde
    await _passa(hass, freezer, 61)
    assert _estado(hass, "sensor", "coleta").state == "ativa"
    assert carregada.runtime_data.data.ligado_desde > antes


async def test_ligado_desde_nao_oscila(hass, carregada, servidor, freezer) -> None:
    antes = _estado(hass, "sensor", "ligado_desde").state
    servidor.ligado_ha += 65
    await _passa(hass, freezer, 61)
    assert _estado(hass, "sensor", "ligado_desde").state == antes


async def test_aparelho_sai_e_entra(hass, carregada, servidor, freezer) -> None:
    servidor.topologia = servidor.topologia.replace("20f1b2000001", "20f1b2000009")
    await _passa(hass, freezer, 61)
    antigo = _estado(hass, "sensor", "sinal_20:f1:b2:00:00:01")
    assert antigo.state == STATE_UNAVAILABLE
    assert _estado(hass, "sensor", "sinal_20:f1:b2:00:00:09").state == "-37"


async def test_senha_trocada_pede_login_e_para(hass, carregada, servidor, freezer) -> None:
    servidor.sid, servidor.senha = None, "bm92YQ=="
    for _ in range(14):
        await _passa(hass, freezer, 61)
    assert servidor.logins == 2
    fluxo = hass.config_entries.flow.async_progress_by_handler(DOMAIN)[0]
    assert fluxo["step_id"] == "reauth_confirm"
    fim = await hass.config_entries.flow.async_configure(
        fluxo["flow_id"], {"username": "dono", "password": "nova"}
    )
    await hass.async_block_till_done()
    assert fim["reason"] == "reauth_successful"
    assert carregada.data[CONF_PASSWORD] == "nova"


async def test_descarregar_encerra_a_sessao(hass, carregada, servidor) -> None:
    assert await hass.config_entries.async_unload(carregada.entry_id)
    assert servidor.sid is None


async def test_configuracao(hass, dados, servidor) -> None:
    fluxo = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    errado = await hass.config_entries.flow.async_configure(
        fluxo["flow_id"], {**dados, "password": "errada"}
    )
    assert errado["errors"] == {"base": "invalid_auth"}
    certo = await hass.config_entries.flow.async_configure(fluxo["flow_id"], dados)
    await hass.async_block_till_done()
    assert certo["type"] is FlowResultType.CREATE_ENTRY
    assert certo["result"].unique_id == MAC
    await hass.config_entries.async_unload(certo["result"].entry_id)


async def test_reconfigurar(hass, carregada, dados) -> None:
    fluxo = await carregada.start_reconfigure_flow(hass)
    fim = await hass.config_entries.flow.async_configure(fluxo["flow_id"], dados)
    await hass.async_block_till_done()
    assert fim["reason"] == "reconfigure_successful"


async def test_diagnostico_nao_identifica(hass, carregada, dados) -> None:
    texto = json.dumps(await async_get_config_entry_diagnostics(hass, carregada))
    leitura = carregada.runtime_data.data.leitura
    segredos = [
        *dados.values(),
        leitura.sistema.mac,
        leitura.internet.ipv4,
        leitura.internet.ipv6,
        *leitura.internet.dns,
    ]
    for aparelho in leitura.aparelhos.values():
        segredos.extend([aparelho.mac, aparelho.nome, aparelho.ip])
    for segredo in filter(None, segredos):
        assert json.dumps(segredo) not in texto
    assert "-17.24" in texto


def test_traducoes_completas() -> None:
    pasta = Path(binary_sensor.__file__).parent / "translations"
    textos = {n: json.loads((pasta / f"{n}.json").read_text("utf-8")) for n in ("en", "pt-BR")}

    def chaves(no, prefixo=""):
        if not isinstance(no, dict):
            return {prefixo}
        return {c for k, v in no.items() for c in chaves(v, f"{prefixo}/{k}")}

    assert chaves(textos["en"]) == chaves(textos["pt-BR"])
    for modulo, nome in ((sensor, "sensor"), (binary_sensor, "binary_sensor")):
        for descricao in modulo.DESCRICOES:
            assert descricao.translation_key in textos["pt-BR"]["entity"][nome]
