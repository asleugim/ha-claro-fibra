"""Servidor que imita o modem: token por requisição, uma sessão por vez e bloqueio."""

from __future__ import annotations

import json
import time

from aiohttp import web

EXPULSO = (
    "<!doctype html><html><script>var pageName = '/';"
    "top.location.replace(pageName);</script></html>"
)
CLASSE_APARELHO = (
    "function USERDevice(Domain,IpAddr,MacAddr,Port,IpType,DevType,DevStatus,PortType,"
    "Time,HostName,IPv4Enabled,IPv6Enabled,DeviceType,UserDevAlias,"
    "UserSpecifiedDeviceType,LeaseTimeRemaining, RealMacAddr, BrandName, OsName, "
    "X_HW_LastChgUtc, NegotiatedRate)\r\n{\r\n\tthis.Domain = Domain;\r\n}\r\n"
)


def aparelho_js(ip: str, mac: str, porta: str, nome: str, velocidade: str) -> str:
    campos = [
        "InternetGatewayDevice.LANDevice.1.X_HW_UserDev.1", ip, mac, porta, "DHCP", "",
        "Online", "ETH", "0:42", nome, "1", "1", "", "", "", "100", "", "", "", "0",
        velocidade,
    ]  # fmt: skip
    return "new USERDevice(" + ",".join(f'"{c}"' for c in campos) + ")"


class ModemFalso:
    """Estado do modem. Os testes mudam os atributos para montar cada situação."""

    def __init__(self) -> None:
        self.senha = "c2VuaGE="  # "senha" em base64
        self.erros = 0
        self.bloqueio = 0
        self.ocupado = False
        self.logins = 0
        self.leituras = 0
        self.sid: str | None = None
        self.token = 0
        self.optica = {
            "LosStatus": "0",
            "TxPower": "2.35 ",
            "RxPower": "-17.24",
            "Voltage": "3351",
            "Bias": "12",
            "Temperature": "48",
        }
        self.registro = "O5"
        self.ligado_ha = 1647722
        self.escapa = str
        self.ultimo_uso = 0.0
        self.topologia = (
            '[{ "mac_address": "2c9452000000", "station_info": [ '
            '{"station_mac": "20f1b2000001", "link": "2.4G", "Rssi": "\\x2d37",'
            '"TxRate": 72, "RxRate": 6, "Noise": "-83", "hostname": "lwip0", '
            '"ip": "198\\x2e51\\x2e100\\x2e79"}, '
            '{"station_mac": "20f1b2000002", "link": "2.4G", "Rssi": "-47",'
            '"TxRate": 72, "RxRate": 6, "Noise": "-83", "hostname": "lwip0", '
            '"ip": "198.51.100.81"}, '
            '{"station_mac": "00f620000003", "link": "5G", "Rssi": "-54",'
            '"TxRate": 325, "RxRate": 433, "Noise": "-88", "hostname": "Mini,]", '
            '"ip": "198.51.100.71"}, '
            '{"station_mac": "00e04c000004", "link": "ethernet", "Rssi": "0",'
            '"TxRate": 0, "RxRate": 0, "Noise": "0", "hostname": "", '
            '"ip": "198.51.100.40"}, ], "child_devices": [  ]}]'
        )

    def app(self) -> web.Application:
        app = web.Application()
        app.router.add_route("*", "/{caminho:.*}", self._responde)
        return app

    def _logado(self, pedido: web.Request) -> bool:
        return self.sid is not None and f"sid={self.sid}" in pedido.headers["Cookie"]

    async def _responde(self, pedido: web.Request) -> web.Response:
        caminho = "/" + pedido.match_info["caminho"]
        corpo = await pedido.text()
        if caminho == "/asp/GetRandCount.asp":
            return web.Response(text="\ufeffrand1")
        if caminho == "/asp/getLoginResult.asp":
            return web.Response(
                text=(
                    f"function() {{\n  loginObj.loginTimes = {self.erros};\n"
                    f"  loginObj.modeCheckTimes = 0;\n"
                    f"  loginObj.lockLeftTime = {self.bloqueio};\n"
                    "  loginObj.errloginlockNum = 3;\n}"
                )
            )
        if caminho == "/login.cgi":
            return self._login(corpo)
        # Medido em 23/12/2026: 57 s parada, a sessão sobrevive; 60 s, não.
        if self.sid == f"s{self.logins}" and time.time() - self.ultimo_uso >= 60:
            self.sid = None
        if not self._logado(pedido):
            return web.Response(status=403, text=EXPULSO)
        self.ultimo_uso = time.time()
        if caminho.endswith("refreshTime.asp"):
            return web.Response(text="\ufeff1")
        if caminho == "/logout.cgi":
            self.sid = None
            return web.Response(text="")
        if caminho.endswith("GetRandToken.asp"):
            self.token += 1
            return web.Response(text=f"\ufefft{self.token}")
        return self._dados(caminho, pedido, corpo)

    def _login(self, corpo: str) -> web.Response:
        self.logins += 1
        assert "x.X_HW_Token=rand1" in corpo
        if self.ocupado:
            return web.Response(text="PrompterDes['s1321']")
        if f"PassWord={self.senha}&" not in corpo or "UserName=dono&" not in corpo:
            self.erros += 1
            return web.Response(text="")
        self.erros = 0
        self.ultimo_uso = time.time()
        self.sid = f"s{self.logins}"
        resposta = web.Response(text="var pageName = 'index.asp';")
        resposta.headers["Set-Cookie"] = (
            f"Cookie=sid={self.sid}:Language:english:id=1;path=/;HttpOnly"
        )
        return resposta

    def _dados(self, caminho: str, pedido: web.Request, corpo: str) -> web.Response:
        if "ajax" in caminho:
            assert f"x.X_HW_Token=t{self.token}" in corpo
            # O modem real devolve lista vazia quando as chaves chegam codificadas.
            if "%7B" in pedido.raw_path.upper():
                return web.json_response({"result": 0})
            return web.Response(text=self.escapa(json.dumps(self._objeto(pedido.query))))
        if caminho.endswith("getOntRegState.asp"):
            self.leituras += 1
            return web.Response(
                text="function() { function OntStateInfo(domain, ONTID, Status) {}\r\n"
                "var gponStateInfo = new Array(new OntStateInfo("
                f'"InternetGatewayDevice.X_HW_DEBUG.AMP.ONT","20","{self.registro}")'
                ",null);}"
            )
        if caminho.endswith("getAssDeviceInfo.asp"):
            return web.Response(text=self.topologia)
        if caminho.endswith("GetLanUserDevInfo.asp"):
            itens = [
                aparelho_js(
                    "198.51.100.40", "00:e0:4c:00:00:04", "LAN3",
                    "servidor\\x20caf\\xc3\\xa9", "1000",
                ),
                "null",
            ]  # fmt: skip
            return web.Response(
                text=CLASSE_APARELHO + "var x = new Array(" + ",".join(itens) + ");"
            )
        raise AssertionError(f"leitura não prevista: {caminho}")

    def _objeto(self, consulta) -> dict:
        if "radio2G" in consulta:
            return {
                "radio2G": [{"instDomainPath": "x", "Enable": "1"}],
                "radio5G": [{"instDomainPath": "x", "Enable": "0"}],
                "result": 0,
            }
        if "a" in consulta:
            return RESPOSTA_WAN
        if consulta["x"].endswith("Optic"):
            return {**self.optica, "result": 0}
        return {
            "ModelName": "HG8145X7b-10",
            "SoftwareVersion": "V5R025C00S178",
            "HardwareVersion": "5148.D",
            "X_HW_LanMac": "2C:94:52:00:00:00",
            "UpTime": str(self.ligado_ha),
            "result": 0,
        }


def _wan(numero: int, servico: str, estado: str, ip: str) -> dict:
    return {
        "instDomainPath": "InternetGatewayDevice.WANDevice.1."
        f"WANConnectionDevice.{numero}.WANIPConnection.1",
        "Enable": "1",
        "ConnectionStatus": estado,
        "X_HW_SERVICELIST": servico,
        "ExternalIPAddress": ip,
        "DNSServers": "192.0.2.8,192.0.2.9" if servico == "INTERNET" else "",
        "X_HW_MacId": str(numero),
    }


def _ipv6(interface: int, origem: str, ip: str) -> dict:
    return {
        "instDomainPath": "InternetGatewayDevice.WANDevice.1."
        f"X_HW_ShowInterface.{interface}.IPv6Address.1",
        "Origin": origem,
        "IPAddress": ip,
    }


RESPOSTA_WAN = {
    "a": [
        _wan(1, "TR069", "Unconfigured", "0.0.0.0"),
        _wan(2, "INTERNET", "Connected", "100.74.0.1"),
        _wan(3, "VOIP", "Connecting", "0.0.0.0"),
    ],
    "b": [],
    "c": [
        {
            "instDomainPath": "InternetGatewayDevice.WANDevice.1.X_HW_ShowInterface.2",
            "ConnectionStatus": "Connected",
        }
    ],
    "d": [
        _ipv6(1, "DHCPv6", "2001:db8::1"),
        _ipv6(2, "LinkLocal", "fe80::1"),
        _ipv6(2, "DHCPv6", "2001:db8::2"),
    ],
    "result": 0,
}
