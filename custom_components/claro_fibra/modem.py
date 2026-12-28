"""Cliente somente leitura do modem Huawei HG8145X7b da Claro. Não depende do Home Assistant."""

from __future__ import annotations

import asyncio
import base64
from collections.abc import Iterator
from dataclasses import dataclass
import ipaddress
import json
import re
from typing import Any

import aiohttp
from yarl import URL

_IGD = "InternetGatewayDevice"
_WAN = f"{_IGD}.WANDevice.{{i}}"
_CGNAT = ipaddress.ip_network("100.64.0.0/10")
_COOKIE_INICIAL = "Cookie=body:Language:english:id=-1"

_TEXTO = r'"(?:[^"\\]|\\.)*"'
_TEXTO_SIMPLES = r"'(?:[^'\\]|\\.)*'"
_ESCAPE = re.compile(r"\\(?:x([0-9a-fA-F]{2})|u([0-9a-fA-F]{4})|(.))", re.DOTALL)
_ESCAPES_JS = {"n": "\n", "r": "\r", "t": "\t"}


class ErroModem(Exception):
    """Falha ao falar com o modem."""


class ErroConexao(ErroModem):
    """O modem não respondeu."""


class RespostaInvalida(ErroModem):
    """O modem respondeu em um formato desconhecido."""


class SessaoPerdida(ErroModem):
    """O modem encerrou a sessão."""


class SenhaRecusada(ErroModem):
    """Usuário ou senha incorretos."""


class LoginBloqueado(ErroModem):
    """O modem bloqueou o login por excesso de tentativas."""


class ModemOcupado(ErroModem):
    """O modem recusou o login sem culpar a senha, em geral por outra sessão aberta."""


@dataclass(frozen=True, slots=True)
class Fibra:
    """Leitura do transceptor óptico e do registro na rede da operadora."""

    rx_dbm: float | None
    tx_dbm: float | None
    temperatura: float | None
    tensao_mv: float | None
    corrente_ma: float | None
    com_luz: bool
    registrado: bool
    estado_ont: str


@dataclass(frozen=True, slots=True)
class Internet:
    """Conexão que leva o serviço de internet."""

    conectada: bool
    ipv4: str | None
    ipv6: str | None
    dns: tuple[str, ...]
    cgnat: bool


@dataclass(frozen=True, slots=True)
class Sistema:
    """Identificação do modem."""

    modelo: str
    versao: str
    hardware: str
    mac: str
    ligado_ha: int


@dataclass(frozen=True, slots=True)
class Aparelho:
    """Aparelho conectado agora. `rede` é "cabo", "2.4G" ou "5G"."""

    mac: str
    nome: str | None
    ip: str | None
    rede: str
    porta: str | None
    sinal: int | None
    ruido: int | None
    tx_mbps: int | None
    rx_mbps: int | None


@dataclass(frozen=True, slots=True)
class Leitura:
    """Tudo o que o modem informou em uma coleta."""

    sistema: Sistema
    fibra: Fibra
    internet: Internet
    wifi_24: bool
    wifi_5: bool
    aparelhos: dict[str, Aparelho]


def _sem_escapes(texto: str) -> str:
    def troca(m: re.Match[str]) -> str:
        if codigo := m[1] or m[2]:
            return chr(int(codigo, 16))
        return _ESCAPES_JS.get(m[3], m[3])

    texto = _ESCAPE.sub(troca, texto)
    # O modem escapa nomes acentuados byte a byte ("\xc3\xa9"), e não caractere a caractere.
    try:
        return texto.encode("latin-1").decode("utf-8")
    except UnicodeError:
        return texto


def _formato(texto: str) -> str:
    """Mostra o começo de uma resposta sem revelar o conteúdo, para o registro de erros."""
    return re.sub(r"\d", "9", re.sub(r"[^\W\d_]", "a", texto[:160]))


def _json(texto: str, origem: str = "") -> Any:
    """Lê o JSON do modem, que usa `\\xHH` e deixa vírgula sobrando no fim das listas."""

    def conserta(m: re.Match[str]) -> str:
        if m[1] is None:
            return m[2]
        return json.dumps(_sem_escapes(m[1][1:-1]))

    # Algumas respostas trazem escapadas até as aspas e chaves. Nelas é preciso desfazer os
    # escapes do texto inteiro, como a tela do modem faz.
    for tentativa in (texto, _sem_escapes(texto)):
        try:
            return json.loads(re.sub(rf"({_TEXTO})|,(\s*[\]}}}}])", conserta, tentativa))
        except ValueError:
            continue
    raise RespostaInvalida(f"{origem}: JSON inesperado, no formato {_formato(texto)!r}")


def _objetos_js(texto: str, classe: str) -> list[dict[str, str]]:
    """Extrai os `new Classe(...)` de uma página, com os nomes do construtor, sem executá-la."""
    assinatura = re.search(rf"function\s+{classe}\s*\(([^)]*)\)", texto)
    if not assinatura:
        raise RespostaInvalida(f"a página não define {classe}")
    campos = [c.strip() for c in assinatura[1].split(",")]
    argumento = rf"{_TEXTO}|{_TEXTO_SIMPLES}|[^,()\"'\s]+"
    chamada = rf"new\s+{classe}\s*\(((?:{_TEXTO}|{_TEXTO_SIMPLES}|[^()\"'])*)\)"
    return [
        dict(
            zip(
                campos,
                (
                    _sem_escapes(v[1:-1] if v[0] in "\"'" else v)
                    for v in re.findall(argumento, m[1])
                ),
                strict=False,
            )
        )
        for m in re.finditer(chamada, texto)
    ]


def _numero(valor: Any) -> float | None:
    try:
        return float(str(valor).strip())
    except ValueError:
        return None


def _inteiro(valor: Any) -> int | None:
    numero = _numero(valor)
    return None if numero is None else int(numero)


def _medida(valor: Any) -> int | None:
    """Sinal ou ruído em dBm. O modem manda zero quando não mediu."""
    return _inteiro(valor) or None


def _mac(valor: str) -> str | None:
    digitos = re.sub(r"[^0-9a-f]", "", valor.lower())
    if len(digitos) != 12:
        return None
    return ":".join(digitos[i : i + 2] for i in range(0, 12, 2))


def _preenchido(valor: Any) -> str | None:
    texto = str(valor or "").strip()
    return None if texto in ("", "--", "0.0.0.0", "::") else texto  # noqa: S104


def _interface(caminho: str) -> str:
    partes = caminho.split(".")
    return partes[4] if len(partes) > 4 else ""


def le_internet(resposta: dict[str, Any]) -> Internet:
    """Escolhe, entre as conexões do modem, a que leva a internet."""
    todas = [*(resposta.get("a") or []), *(resposta.get("b") or [])]
    if not todas:
        # Lista vazia é consulta mal entendida, e não queda: avisar "sem internet" seria falso.
        raise RespostaInvalida("o modem não listou as conexões")
    conexoes = [c for c in todas if "INTERNET" in c.get("X_HW_SERVICELIST", "").upper()]
    if not conexoes:
        return Internet(False, None, None, (), False)
    conexao = next((c for c in conexoes if c.get("ConnectionStatus") == "Connected"), conexoes[0])
    interface = conexao.get("X_HW_MacId")
    ipv6 = next(
        (
            ip
            for d in resposta.get("d") or []
            if interface
            and _interface(d["instDomainPath"]) == interface
            and d.get("Origin", "").upper() != "LINKLOCAL"
            and (ip := _preenchido(d.get("IPAddress")))
        ),
        None,
    )
    ipv6_conectado = any(
        interface
        and _interface(c["instDomainPath"]) == interface
        and c.get("ConnectionStatus") == "Connected"
        for c in resposta.get("c") or []
    )
    ipv4 = _preenchido(conexao.get("ExternalIPAddress"))
    try:
        cgnat = ipv4 is not None and ipaddress.ip_address(ipv4) in _CGNAT
    except ValueError:
        cgnat = False
    return Internet(
        conectada=conexao.get("ConnectionStatus") == "Connected" or ipv6_conectado,
        ipv4=ipv4,
        ipv6=ipv6,
        dns=tuple(filter(None, conexao.get("DNSServers", "").split(","))),
        cgnat=cgnat,
    )


def _estacoes(no: dict[str, Any]) -> Iterator[dict[str, Any]]:
    yield from (e for e in no.get("station_info") or [] if e)
    for filho in no.get("child_devices") or []:
        yield from _estacoes(filho)


def le_aparelhos(topologia: str, conhecidos: str) -> dict[str, Aparelho]:
    """Junta a topologia (quem está conectado e o sinal) com a lista de nomes e portas."""
    nomes = {
        mac: d for d in _objetos_js(conhecidos, "USERDevice") if (mac := _mac(d.get("MacAddr", "")))
    }
    aparelhos: dict[str, Aparelho] = {}
    for no in _json(topologia, "getAssDeviceInfo.asp"):
        for estacao in _estacoes(no):
            if not (mac := _mac(estacao.get("station_mac", ""))):
                continue
            ligacao = estacao.get("link", "")
            wifi = ligacao in ("2.4G", "5G")
            dados = nomes.get(mac, {})
            aparelhos[mac] = Aparelho(
                mac=mac,
                nome=_preenchido(estacao.get("hostname")) or _preenchido(dados.get("HostName")),
                ip=_preenchido(estacao.get("ip")) or _preenchido(dados.get("IpAddr")),
                rede=ligacao if wifi else "cabo",
                porta=_preenchido(dados.get("Port")),
                sinal=_medida(estacao.get("Rssi")) if wifi else None,
                ruido=_medida(estacao.get("Noise")) if wifi else None,
                # No cabo o modem manda zero na topologia; a velocidade está na outra lista.
                tx_mbps=_inteiro(estacao.get("TxRate") if wifi else dados.get("NegotiatedRate")),
                rx_mbps=_inteiro(estacao.get("RxRate") if wifi else dados.get("NegotiatedRate")),
            )
    return aparelhos


class Modem:
    """Uma sessão no modem. Entrar encerra qualquer outra sessão da mesma conta."""

    def __init__(self, http: aiohttp.ClientSession, host: str, usuario: str, senha: str) -> None:
        self._http = http
        self._base = f"http://{host}"
        self._usuario = usuario
        self._senha = senha
        self._cookie: str | None = None
        self._trava = asyncio.Lock()

    @property
    def conectado(self) -> bool:
        """Diz se há sessão aberta, até onde o cliente sabe."""
        return self._cookie is not None

    async def _requisita(
        self, metodo: str, caminho: str, corpo: str | None = None
    ) -> tuple[int, list[str], str]:
        """Devolve código HTTP, cabeçalhos Set-Cookie e texto."""
        cabecalhos = {
            "Cookie": self._cookie or _COOKIE_INICIAL,
            "Referer": f"{self._base}/",
            "X-Requested-With": "XMLHttpRequest",
        }
        if corpo is not None:
            cabecalhos["Content-Type"] = "application/x-www-form-urlencoded"
        try:
            async with self._http.request(
                metodo,
                # O modem não reconhece "{i}" codificado como "%7Bi%7D" e devolve lista vazia.
                URL(self._base + caminho, encoded=True),
                data=corpo,
                headers=cabecalhos,
                allow_redirects=False,
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resposta:
                texto = (await resposta.read()).decode("utf-8-sig", "replace")
                return resposta.status, resposta.headers.getall("Set-Cookie", []), texto
        except (aiohttp.ClientError, TimeoutError) as erro:
            raise ErroConexao(f"{caminho}: {type(erro).__name__}") from erro

    async def _le(self, caminho: str, corpo: str | None = None) -> str:
        """Lê uma página que exige sessão."""
        status, _, texto = await self._requisita("GET" if corpo is None else "POST", caminho, corpo)
        # Sem sessão, o modem devolve uma página que recarrega o site, às vezes com código 200.
        if status == 403 or "top.location" in texto:
            self._cookie = None
            raise SessaoPerdida(caminho)
        if status != 200:
            raise RespostaInvalida(f"{caminho}: HTTP {status}")
        return texto

    async def _objeto(self, consulta: str, campos: list[str]) -> dict[str, Any]:
        token = (await self._le("/html/ssmp/common/GetRandToken.asp")).strip()
        resposta = _json(
            await self._le(
                f"/{consulta}&RequestFile=/",
                "&".join([*campos, f"x.X_HW_Token={token}"]),
            ),
            consulta,
        )
        if not isinstance(resposta, dict) or resposta.get("result") != 0:
            raise RespostaInvalida(f"o modem recusou {consulta}")
        return resposta

    async def _tentativas(self) -> tuple[int, bool]:
        """Devolve as tentativas erradas e se o login está bloqueado."""
        _, _, texto = await self._requisita("GET", "/asp/getLoginResult.asp")
        valores = {k: int(v) for k, v in re.findall(r"loginObj\.(\w+)\s*=\s*'?(\d+)", texto)}
        if "loginTimes" not in valores:
            raise RespostaInvalida("não parece ser o modem da Claro")
        erros = max(valores["loginTimes"], valores.get("modeCheckTimes", 0))
        limite = valores.get("errloginlockNum", 3)
        return erros, erros >= limite and valores.get("lockLeftTime", 0) > 0

    async def _entra(self) -> None:
        _, bloqueado = await self._tentativas()
        if bloqueado:
            raise LoginBloqueado
        _, _, token = await self._requisita("GET", "/asp/GetRandCount.asp")
        senha = base64.b64encode(self._senha.encode("latin-1", "replace")).decode()
        _, cookies, texto = await self._requisita(
            "POST",
            "/login.cgi",
            f"UserName={self._usuario}&PassWord={senha}&x.X_HW_Token={token.strip()}",
        )
        for cookie in cookies:
            if achado := re.match(r"\w*Cookie\w*=[^;]*sid=[^;]+", cookie):
                self._cookie = achado[0]
                return
        # Aviso da própria tela para "há outro usuário na página ou limite de usuários".
        if "s1321" in texto:
            raise ModemOcupado
        erros, bloqueado = await self._tentativas()
        if bloqueado:
            raise LoginBloqueado
        if erros:
            raise SenhaRecusada
        raise ModemOcupado

    async def le(self) -> Leitura:
        """Faz uma coleta completa, entrando no modem se ainda não houver sessão."""
        async with self._trava:
            if not self._cookie:
                await self._entra()
            return await self._coleta()

    async def mantem(self) -> None:
        """Avisa que a sessão está em uso, como a tela do modem faz enquanto está aberta."""
        async with self._trava:
            if not self._cookie:
                return
            resposta = await self._le("/html/ssmp/common/refreshTime.asp")
            if not resposta.strip().startswith("1"):
                self._cookie = None
                raise SessaoPerdida("refreshTime.asp")

    async def _coleta(self) -> Leitura:
        # Só objetos que a tela da Claro também lê: pedir outros faz o modem encerrar a sessão.
        sistema = await self._objeto(
            f"getajax.cgi?x={_IGD}.DeviceInfo",
            [
                "ModelName",
                "SoftwareVersion",
                "HardwareVersion",
                "X_HW_LanMac",
                "UpTime",
            ],
        )
        optica = await self._objeto(
            f"getajax.cgi?x={_IGD}.X_HW_DEBUG.AMP.Optic",
            ["LosStatus", "TxPower", "RxPower", "Voltage", "Bias", "Temperature"],
        )
        radios = await self._objeto(
            f"getajax_ex.cgi?radio2G={_IGD}.LANDevice.1.WiFi.Radio.1"
            f"&radio5G={_IGD}.LANDevice.1.WiFi.Radio.2",
            ["radio2G.Enable", "radio5G.Enable"],
        )
        campos_wan = [
            "Enable",
            "ConnectionStatus",
            "X_HW_SERVICELIST",
            "ExternalIPAddress",
            "DNSServers",
            "X_HW_MacId",
        ]
        wan = await self._objeto(
            f"getajax_ex.cgi?a={_WAN}.WANConnectionDevice.{{i}}.WANIPConnection.{{i}}"
            f"&b={_WAN}.WANConnectionDevice.{{i}}.WANPPPConnection.{{i}}"
            f"&c={_WAN}.X_HW_ShowInterface.{{i}}"
            f"&d={_WAN}.X_HW_ShowInterface.{{i}}.IPv6Address.{{i}}",
            [
                *(f"{no}.{campo}" for no in "ab" for campo in campos_wan),
                "c.ConnectionStatus",
                "d.Origin",
                "d.IPAddress",
            ],
        )
        registro = _objetos_js(
            await self._le("/html/ssmp/common/getOntRegState.asp"), "OntStateInfo"
        )
        estado = registro[0].get("Status", "").upper() if registro else ""
        aparelhos = le_aparelhos(
            await self._le("/html/bbsp/common/getAssDeviceInfo.asp"),
            await self._le("/html/bbsp/common/GetLanUserDevInfo.asp"),
        )
        mac = _mac(sistema.get("X_HW_LanMac", ""))
        ligado_ha = _inteiro(sistema.get("UpTime"))
        if mac is None or ligado_ha is None:
            raise RespostaInvalida("o modem não informou o MAC ou o tempo ligado")
        return Leitura(
            sistema=Sistema(
                modelo=sistema.get("ModelName", ""),
                versao=sistema.get("SoftwareVersion", ""),
                hardware=sistema.get("HardwareVersion", ""),
                mac=mac,
                ligado_ha=ligado_ha,
            ),
            fibra=Fibra(
                rx_dbm=_numero(optica.get("RxPower")),
                tx_dbm=_numero(optica.get("TxPower")),
                temperatura=_numero(optica.get("Temperature")),
                tensao_mv=_numero(optica.get("Voltage")),
                corrente_ma=_numero(optica.get("Bias")),
                com_luz=optica.get("LosStatus") == "0",
                registrado=estado in ("O5", "O5AUTH"),
                estado_ont=estado,
            ),
            internet=le_internet(wan),
            wifi_24=_radio_ligado(radios, "radio2G"),
            wifi_5=_radio_ligado(radios, "radio5G"),
            aparelhos=aparelhos,
        )

    async def sai(self) -> None:
        """Encerra a sessão, para não ocupar a vaga de quem quiser abrir a página."""
        async with self._trava:
            if not self._cookie:
                return
            try:
                token = (await self._le("/html/ssmp/common/GetRandToken.asp")).strip()
                await self._requisita("POST", "/logout.cgi", f"x.X_HW_Token={token}")
            except ErroModem:
                pass
            finally:
                self._cookie = None


def _radio_ligado(radios: dict[str, Any], nome: str) -> bool:
    lista = radios.get(nome) or [{}]
    return lista[0].get("Enable") == "1"
