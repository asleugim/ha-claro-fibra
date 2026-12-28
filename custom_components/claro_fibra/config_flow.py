"""Tela de configuração da integração."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

from aiohttp import DummyCookieJar
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
import voluptuous as vol

from .const import DOMAIN, HOST_PADRAO
from .modem import (
    ErroConexao,
    ErroModem,
    Leitura,
    LoginBloqueado,
    Modem,
    ModemOcupado,
    SenhaRecusada,
    SessaoPerdida,
)

_LOGGER = logging.getLogger(__name__)

_SENHA = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
_LOGIN = {vol.Required(CONF_USERNAME): str, vol.Required(CONF_PASSWORD): _SENHA}
_COMPLETO = vol.Schema({vol.Required(CONF_HOST, default=HOST_PADRAO): str, **_LOGIN})


class ClaroFibraConfigFlow(ConfigFlow, domain=DOMAIN):
    """Pede o endereço e o login do modem."""

    VERSION = 1

    async def _testa(self, dados: Mapping[str, Any]) -> tuple[Leitura | None, dict[str, str]]:
        modem = Modem(
            async_create_clientsession(self.hass, cookie_jar=DummyCookieJar()),
            dados[CONF_HOST],
            dados[CONF_USERNAME],
            dados[CONF_PASSWORD],
        )
        try:
            return await modem.le(), {}
        except SenhaRecusada:
            erro = "invalid_auth"
        except LoginBloqueado:
            erro = "bloqueado"
        except ModemOcupado, SessaoPerdida:
            erro = "ocupado"
        except ErroConexao:
            erro = "cannot_connect"
        except ErroModem as falha:
            _LOGGER.warning("Resposta inesperada do modem: %s", falha)
            erro = "resposta_invalida"
        finally:
            await modem.sai()
        return None, {"base": erro}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Primeira configuração."""
        erros: dict[str, str] = {}
        if user_input is not None:
            leitura, erros = await self._testa(user_input)
            if leitura:
                await self.async_set_unique_id(leitura.sistema.mac)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title="Modem Claro", data=user_input)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(_COMPLETO, _sem_senha(user_input)),
            errors=erros,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Troca de endereço ou de login."""
        entrada = self._get_reconfigure_entry()
        erros: dict[str, str] = {}
        if user_input is not None:
            leitura, erros = await self._testa(user_input)
            if leitura:
                await self.async_set_unique_id(leitura.sistema.mac)
                self._abort_if_unique_id_mismatch(reason="outro_modem")
                return self.async_update_reload_and_abort(entrada, data=user_input)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                _COMPLETO, _sem_senha(user_input or entrada.data)
            ),
            errors=erros,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """O modem recusou a senha guardada."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pede o login de novo."""
        entrada = self._get_reauth_entry()
        erros: dict[str, str] = {}
        if user_input is not None:
            leitura, erros = await self._testa({**entrada.data, **user_input})
            if leitura:
                await self.async_set_unique_id(leitura.sistema.mac)
                self._abort_if_unique_id_mismatch(reason="outro_modem")
                return self.async_update_reload_and_abort(entrada, data_updates=user_input)
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(_LOGIN), _sem_senha(user_input or entrada.data)
            ),
            errors=erros,
        )


def _sem_senha(dados: Mapping[str, Any] | None) -> dict[str, Any]:
    return {k: v for k, v in (dados or {}).items() if k != CONF_PASSWORD}
