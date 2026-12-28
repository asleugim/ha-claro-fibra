"""Coleta periódica dos dados do modem."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import DOMAIN, INTERVALO, PAUSA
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

type ClaroFibraEntry = ConfigEntry[Coletor]


@dataclass(frozen=True, slots=True)
class Dados:
    """Última leitura e o que se sabe sobre ela."""

    leitura: Leitura
    lida_em: datetime
    ligado_desde: datetime
    pausada: bool = False


class Coletor(DataUpdateCoordinator[Dados]):
    """Lê o modem a cada minuto e cede a vez a quem abrir a página dele."""

    config_entry: ClaroFibraEntry

    def __init__(self, hass: HomeAssistant, entry: ClaroFibraEntry, modem: Modem) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=INTERVALO,
        )
        self.modem = modem
        self._pausada_ate: datetime | None = None
        self._rede_falhou = False
        # Sem revezamento, a coleta que coincide com o sinal de presença entraria de novo no
        # modem antes de a pausa valer, expulsando quem acabou de abrir a página.
        self._vez = asyncio.Lock()

    async def _async_update_data(self) -> Dados:
        async with self._vez:
            return await self._coleta()

    async def _coleta(self) -> Dados:
        agora = dt_util.utcnow()
        if self._pausada_ate and agora < self._pausada_ate:
            return self._em_pausa()
        self._pausada_ate = None

        try:
            leitura = await self._le()
        except SenhaRecusada as erro:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="senha_recusada"
            ) from erro
        except (SessaoPerdida, ModemOcupado, LoginBloqueado) as erro:
            _LOGGER.debug("Coleta pausada: %s", type(erro).__name__)
            self._pausa()
            return self._em_pausa()
        except ErroModem as erro:
            self._rede_falhou = isinstance(erro, ErroConexao)
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="falha_leitura",
                translation_placeholders={"erro": str(erro)},
            ) from erro

        self._rede_falhou = False
        return Dados(leitura, agora, self._ligado_desde(agora, leitura))

    async def async_mantem(self, _: datetime) -> None:
        """Mantém a sessão viva entre as coletas e percebe logo quando alguém a toma."""
        async with self._vez:
            try:
                await self.modem.mantem()
            except SessaoPerdida:
                if not self._rede_falhou:
                    self._pausa()
                    self.async_set_updated_data(self._em_pausa())
            except ErroConexao:
                self._rede_falhou = True
            except ErroModem as erro:
                _LOGGER.debug("Sinal de presença recusado: %s", erro)

    @callback
    def _pausa(self) -> None:
        self._pausada_ate = dt_util.utcnow() + PAUSA

    async def _le(self) -> Leitura:
        try:
            return await self.modem.le()
        except SessaoPerdida:
            # Depois de falha de rede, a sessão sumiu porque o modem reiniciou, e não porque
            # alguém entrou na página. Não há a quem ceder a vez.
            if not self._rede_falhou:
                raise
            return await self.modem.le()

    def _em_pausa(self) -> Dados:
        if self.data is None:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="modem_ocupado",
                retry_after=PAUSA.total_seconds(),
            )
        return Dados(self.data.leitura, self.data.lida_em, self.data.ligado_desde, pausada=True)

    def _ligado_desde(self, agora: datetime, leitura: Leitura) -> datetime:
        calculado = agora - timedelta(seconds=leitura.sistema.ligado_ha)
        # A conta oscila alguns segundos a cada leitura; sem isto o histórico teria um
        # "reinício" novo por minuto.
        if self.data and abs(calculado - self.data.ligado_desde) < timedelta(minutes=2):
            return self.data.ligado_desde
        return calculado.replace(microsecond=0)
