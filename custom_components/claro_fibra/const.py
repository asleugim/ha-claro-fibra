"""Constantes da integração Claro Fibra."""

from datetime import timedelta

DOMAIN = "claro_fibra"
HOST_PADRAO = "192.168.0.1"

INTERVALO = timedelta(seconds=60)
# O modem encerra a sessão com cerca de 60 segundos sem uso (medido em 23/12/2026).
PRESENCA = timedelta(seconds=20)
# Entrar no modem derruba quem está na página dele. Dez minutos bastam para o dono mexer
# no que precisa sem ser expulso pela coleta.
PAUSA = timedelta(minutes=10)

# Faixa que a tela do modem considera normal para GPON.
RX_MINIMO = -27.0
RX_MAXIMO = -8.0
