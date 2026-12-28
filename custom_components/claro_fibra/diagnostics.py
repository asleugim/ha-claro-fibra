"""Diagnóstico para baixar, sem dados que identifiquem a casa."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .coordinator import ClaroFibraEntry

_OCULTAR = {"host", "username", "password", "mac", "nome", "ip", "ipv4", "ipv6", "dns"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ClaroFibraEntry
) -> dict[str, Any]:
    """Devolve a configuração e a última leitura."""
    dados = entry.runtime_data.data
    leitura = asdict(dados.leitura)
    # O MAC é a chave do dicionário, e a ocultação só alcança valores.
    leitura["aparelhos"] = list(leitura["aparelhos"].values())
    return {
        "configuracao": async_redact_data(dict(entry.data), _OCULTAR),
        "lida_em": dados.lida_em.isoformat(),
        "pausada": dados.pausada,
        "leitura": async_redact_data(leitura, _OCULTAR),
    }
