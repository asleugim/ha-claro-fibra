"""Ambiente comum dos testes."""

from aiohttp.test_utils import TestServer
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.claro_fibra.const import DOMAIN

from .modem_falso import ModemFalso


@pytest.fixture(autouse=True)
def _integracao(enable_custom_integrations, socket_enabled):
    """Libera integrações próprias e a conexão com o modem falso, em 127.0.0.1."""


@pytest.fixture
async def servidor(hass):
    """Modem falso no ar, com o endereço dele."""
    modem = ModemFalso()
    async with TestServer(modem.app()) as no_ar:
        modem.endereco = f"127.0.0.1:{no_ar.port}"
        modem.no_ar = no_ar
        yield modem


@pytest.fixture
def dados(servidor):
    """Configuração correta."""
    return {
        CONF_HOST: servidor.endereco,
        CONF_USERNAME: "dono",
        CONF_PASSWORD: "senha",
    }


@pytest.fixture
async def entrada(hass, dados):
    """Integração configurada, ainda não carregada."""
    item = MockConfigEntry(
        domain=DOMAIN, data=dados, unique_id="2c:94:52:00:00:00", title="Modem Claro"
    )
    item.add_to_hass(hass)
    return item
