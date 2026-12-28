"""Sensores do modem e dos aparelhos no Wi-Fi."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import ClaroFibraEntry, Coletor, Dados
from .entity import EntidadeModem
from .modem import Aparelho


@dataclass(frozen=True, kw_only=True)
class DescricaoSensor(SensorEntityDescription):
    """Descrição com as funções que extraem valor e atributos."""

    valor: Callable[[Dados], float | int | str | datetime | None]
    atributos: Callable[[Dados], dict[str, Any]] | None = None


def _conta(rede: str) -> Callable[[Dados], int]:
    return lambda d: sum(a.rede == rede for a in d.leitura.aparelhos.values())


def _lista(dados: Dados) -> dict[str, Any]:
    return {
        "aparelhos": [
            asdict(a) for a in sorted(dados.leitura.aparelhos.values(), key=lambda a: a.mac)
        ]
    }


DESCRICOES = (
    DescricaoSensor(
        key="rx",
        translation_key="rx",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        valor=lambda d: d.leitura.fibra.rx_dbm,
    ),
    DescricaoSensor(
        key="tx",
        translation_key="tx",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        valor=lambda d: d.leitura.fibra.tx_dbm,
    ),
    DescricaoSensor(
        key="temperatura",
        translation_key="temperatura",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        valor=lambda d: d.leitura.fibra.temperatura,
    ),
    DescricaoSensor(
        key="tensao",
        translation_key="tensao",
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.MILLIVOLT,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        valor=lambda d: d.leitura.fibra.tensao_mv,
    ),
    DescricaoSensor(
        key="corrente",
        translation_key="corrente",
        device_class=SensorDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.MILLIAMPERE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        valor=lambda d: d.leitura.fibra.corrente_ma,
    ),
    DescricaoSensor(
        key="ipv4",
        translation_key="ipv4",
        entity_category=EntityCategory.DIAGNOSTIC,
        valor=lambda d: d.leitura.internet.ipv4,
        atributos=lambda d: {"dns": list(d.leitura.internet.dns)},
    ),
    DescricaoSensor(
        key="ipv6",
        translation_key="ipv6",
        entity_category=EntityCategory.DIAGNOSTIC,
        valor=lambda d: d.leitura.internet.ipv6,
    ),
    DescricaoSensor(
        key="ligado_desde",
        translation_key="ligado_desde",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        valor=lambda d: d.ligado_desde,
    ),
    DescricaoSensor(
        key="aparelhos",
        translation_key="aparelhos",
        state_class=SensorStateClass.MEASUREMENT,
        valor=lambda d: len(d.leitura.aparelhos),
        atributos=_lista,
    ),
    DescricaoSensor(
        key="aparelhos_cabo",
        translation_key="aparelhos_cabo",
        state_class=SensorStateClass.MEASUREMENT,
        valor=_conta("cabo"),
    ),
    DescricaoSensor(
        key="aparelhos_24",
        translation_key="aparelhos_24",
        state_class=SensorStateClass.MEASUREMENT,
        valor=_conta("2.4G"),
    ),
    DescricaoSensor(
        key="aparelhos_5",
        translation_key="aparelhos_5",
        state_class=SensorStateClass.MEASUREMENT,
        valor=_conta("5G"),
    ),
    DescricaoSensor(
        key="coleta",
        translation_key="coleta",
        device_class=SensorDeviceClass.ENUM,
        options=["ativa", "pausada"],
        entity_category=EntityCategory.DIAGNOSTIC,
        valor=lambda d: "pausada" if d.pausada else "ativa",
        atributos=lambda d: {"ultima_leitura": d.lida_em},
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ClaroFibraEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Cria os sensores do modem e um de sinal para cada aparelho visto no Wi-Fi."""
    coletor = entry.runtime_data
    async_add_entities(SensorModem(coletor, d) for d in DESCRICOES)
    vistos: set[str] = set()

    @callback
    def _novos() -> None:
        aparelhos = coletor.data.leitura.aparelhos
        novos = [a for m, a in aparelhos.items() if m not in vistos and a.rede != "cabo"]
        if not novos:
            return
        vistos.update(a.mac for a in novos)
        nomes = [a.nome for a in aparelhos.values()]
        async_add_entities(
            SensorSinal(coletor, a, _nome(a, nomes.count(a.nome) > 1)) for a in novos
        )

    _novos()
    entry.async_on_unload(coletor.async_add_listener(_novos))


def _nome(aparelho: Aparelho, repetido: bool) -> str:
    if aparelho.nome is None:
        return aparelho.mac
    # Lâmpadas e tomadas costumam se apresentar todas com o mesmo nome ("lwip0").
    return f"{aparelho.nome} {aparelho.mac[-5:]}" if repetido else aparelho.nome


class SensorModem(EntidadeModem, SensorEntity):
    """Valor lido do modem."""

    entity_description: DescricaoSensor
    # Mudam a cada minuto e encheriam o banco do histórico sem utilidade.
    _unrecorded_attributes = frozenset({"aparelhos", "ultima_leitura"})

    def __init__(self, coletor: Coletor, descricao: DescricaoSensor) -> None:
        super().__init__(coletor, descricao.key)
        self.entity_description = descricao

    @property
    def native_value(self) -> float | int | str | datetime | None:
        """Valor da última leitura."""
        return self.entity_description.valor(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> Mapping[str, Any] | None:
        """Detalhes da última leitura."""
        if (atributos := self.entity_description.atributos) is None:
            return None
        return atributos(self.coordinator.data)


class SensorSinal(EntidadeModem, SensorEntity):
    """Sinal com que o modem recebe um aparelho do Wi-Fi."""

    _attr_translation_key = "sinal_aparelho"
    _attr_device_class = SensorDeviceClass.SIGNAL_STRENGTH
    _attr_native_unit_of_measurement = SIGNAL_STRENGTH_DECIBELS_MILLIWATT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _unrecorded_attributes = frozenset({"ip", "ruido", "tx_mbps", "rx_mbps"})

    def __init__(self, coletor: Coletor, aparelho: Aparelho, nome: str) -> None:
        super().__init__(coletor, f"sinal_{aparelho.mac}")
        self._mac = aparelho.mac
        self._attr_translation_placeholders = {"aparelho": nome}

    @property
    def _aparelho(self) -> Aparelho | None:
        return self.coordinator.data.leitura.aparelhos.get(self._mac)

    @property
    def available(self) -> bool:
        """Só existe sinal enquanto o aparelho está no Wi-Fi."""
        return super().available and self._aparelho is not None

    @property
    def native_value(self) -> int | None:
        """Sinal em dBm."""
        return self._aparelho.sinal if self._aparelho else None

    @property
    def extra_state_attributes(self) -> Mapping[str, Any] | None:
        """Rede, ruído e velocidades."""
        if (aparelho := self._aparelho) is None:
            return None
        return {
            "mac": aparelho.mac,
            "ip": aparelho.ip,
            "rede": aparelho.rede,
            "ruido": aparelho.ruido,
            "tx_mbps": aparelho.tx_mbps,
            "rx_mbps": aparelho.rx_mbps,
        }
