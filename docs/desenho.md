# Como a integração funciona

A integração consulta as mesmas páginas usadas pelo painel local do Huawei HG8145X7b-10 da Claro. As observações abaixo vêm do firmware `V5R025C00S178`. Outras versões podem ter formatos, limites de sessão e faixas de sinal diferentes.

## Arquitetura

O Home Assistant mantém a configuração e as credenciais. Cada entrada cria um cliente `Modem` e um coordenador `Coletor`. O cliente transforma as respostas em uma `Leitura` com dados do sistema, da fibra, da conexão, dos rádios e dos aparelhos. Os sensores compartilham essa leitura. Adicionar um sensor que usa os mesmos dados não gera consultas extras.

A integração personalizada permite configurar e renovar o login pela interface do Home Assistant. Todo o processamento ocorre localmente, sem serviço auxiliar nem broker MQTT.

## Sessão e coleta

- O cliente abre uma sessão e realiza uma coleta completa a cada 60 segundos. Entre coletas, acessa `refreshTime.asp` a cada 20 segundos. No firmware observado, uma sessão ociosa expira em cerca de um minuto.
- O coordenador serializa as leituras e os sinais de presença. Se perder a sessão com a rede funcionando, presume que alguém abriu o painel. Aguarda 10 minutos, mantém os últimos valores e marca a coleta como pausada. Um modem ocupado ou temporariamente bloqueado também provoca uma pausa.
- Na primeira leitura ainda não existem valores para manter. Nesse caso, o Home Assistant recebe uma indicação para tentar novamente depois da pausa.
- Uma perda de sessão após falha de rede pode indicar reinício do modem. O cliente volta a entrar sem aplicar a pausa de uso do painel.
- Uma senha recusada solicita reautenticação. O firmware observado pode bloquear o acesso após três tentativas incorretas.
- Ao descarregar a integração ou encerrar o Home Assistant, o cliente tenta fechar a sessão.

## Particularidades do firmware

- `login.cgi` usa a senha em Base64 e um token de `GetRandCount.asp`. A sessão é identificada por cookie. O tráfego usa HTTP.
- As leituras de objetos TR-069 em `getajax.cgi` e `getajax_ex.cgi` exigem um token novo a cada requisição. A consulta a `WANIPConnection.1.Stats` encerrou a sessão durante o desenvolvimento. Por isso o cliente mantém as consultas usadas pelo painel.
- O marcador `{i}` deve seguir literalmente na URL. Com `%7Bi%7D`, o modem pode devolver uma lista vazia. Uma lista WAN vazia é tratada como erro de leitura para evitar um falso alerta de queda.
- Algumas respostas trazem aspas e chaves escapadas, como `\x22`. O cliente interpreta os dados sem executar o JavaScript retornado pelo modem.
- O painel associa a lista de aparelhos à topologia pelo MAC. O cliente faz a mesma associação para obter nomes, portas e velocidades. Um sinal Wi-Fi igual a zero indica ausência de medição.
- A página `getBasicWifi.asp` expõe a senha da rede. A integração não a consulta e por isso omite canal e nome da rede.

## Diagnóstico

O MAC identifica o modem e os aparelhos internamente. Antes de gerar o diagnóstico, a integração transforma o dicionário de aparelhos em uma lista para evitar que os MACs permaneçam nas chaves. Depois, oculta os valores sensíveis definidos em `diagnostics.py`. Veja [Segurança e privacidade](../SECURITY.md).
