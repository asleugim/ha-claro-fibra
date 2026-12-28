"""Sensores de ligado e desligado do modem."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import RX_MAXIMO, RX_MINIMO
from .coordinator import ClaroFibraEntry
from .entity import EntidadeModem
from .modem import Leitura


def _fibra_com_problema(leitura: Leitura) -> bool:
    fibra = leitura.fibra
    return not fibra.com_luz or fibra.rx_dbm is None or not RX_MINIMO <= fibra.rx_dbm <= RX_MAXIMO


@dataclass(frozen=True, kw_only=True)
class DescricaoBinaria(BinarySensorEntityDescription):
    """Descrição com a função que extrai o valor."""

    valor: Callable[[Leitura], bool]


DESCRICOES = (
    DescricaoBinaria(
        key="internet",
        translation_key="internet",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        valor=lambda x: x.internet.conectada,
    ),
    DescricaoBinaria(
        key="registro",
        translation_key="registro",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        valor=lambda x: x.fibra.registrado,
    ),
    DescricaoBinaria(
        key="problema_fibra",
        translation_key="problema_fibra",
        device_class=BinarySensorDeviceClass.PROBLEM,
        valor=_fibra_com_problema,
    ),
    DescricaoBinaria(key="wifi_24", translation_key="wifi_24", valor=lambda x: x.wifi_24),
    DescricaoBinaria(key="wifi_5", translation_key="wifi_5", valor=lambda x: x.wifi_5),
    DescricaoBinaria(
        key="cgnat",
        translation_key="cgnat",
        entity_category=EntityCategory.DIAGNOSTIC,
        valor=lambda x: x.internet.cgnat,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ClaroFibraEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Cria os sensores binários."""
    async_add_entities(SensorBinario(entry.runtime_data, d) for d in DESCRICOES)


class SensorBinario(EntidadeModem, BinarySensorEntity):
    """Estado de ligado e desligado lido do modem."""

    entity_description: DescricaoBinaria

    def __init__(self, coletor, descricao: DescricaoBinaria) -> None:
        super().__init__(coletor, descricao.key)
        self.entity_description = descricao

    @property
    def is_on(self) -> bool:
        """Valor da última leitura."""
        return self.entity_description.valor(self.coordinator.data.leitura)
