# Claro Fibra para Home Assistant

Monitore a potência do sinal óptico, o estado da internet e os aparelhos conectados ao modem **Huawei HG8145X7b-10** pelo Home Assistant. A integração consulta a interface local do modem a cada minuto. Ela não altera configurações nem reinicia o equipamento.

Projeto independente, sem vínculo com a Claro ou a Huawei.

[Instalação](#instalação) · [Configuração](#configuração) · [Sensores](#sensores) · [Solução de problemas](#solução-de-problemas) · [Contribuições](CONTRIBUTING.md)

## Antes de instalar

- **Compatibilidade conhecida** — Huawei HG8145X7b-10 com firmware `V5R025C00S178` da Claro. Outros modelos e firmwares podem responder de forma diferente.
- **Home Assistant** — o ambiente de testes usa a versão `2026.12.3`. O código exige Python 3.14. A versão mínima do Home Assistant ainda não foi determinada.
- **Acesso local** — o Home Assistant precisa alcançar a página de administração do modem. Tenha à mão o usuário e a senha dessa página.

> [!IMPORTANT]
> O modem usa HTTP sem criptografia. Use apenas em uma rede confiável. Confira o endereço antes de informar a senha e mantenha a administração do modem fora da internet.

## Instalação

Escolha um dos métodos abaixo. Depois de instalar ou atualizar, **reinicie o Home Assistant**.

### Pelo HACS

1. Abra o HACS e, no menu de três pontos, selecione **Repositórios personalizados**.
2. Adicione `https://github.com/asleugim/ha-claro-fibra` com o tipo **Integração**.
3. Procure **Claro Fibra** no HACS e selecione **Baixar**.

### Manualmente

1. Baixe o código em **Code → Download ZIP** no GitHub e extraia o arquivo.
2. Localize a pasta de configuração do Home Assistant, onde está `configuration.yaml`.
3. Copie a pasta [claro_fibra](custom_components/claro_fibra) inteira para `custom_components` dentro dessa pasta. Crie `custom_components` se necessário.

Confira se o arquivo ficou em `custom_components/claro_fibra/manifest.json`. Em uma instalação com Docker, use a pasta do host montada em `/config`.

Se tiver Bash, também pode executar o instalador na raiz do projeto, indicando a pasta que contém `configuration.yaml`.

```bash
bash instalar.sh /caminho/para/config
```

O script cria as pastas necessárias, substitui os arquivos distribuídos e preserva os demais. Para atualizar, repita o método que usou para instalar.

## Configuração

1. Feche a página de administração do modem para evitar conflito de sessão.
2. No Home Assistant, abra **Configurações → Dispositivos e serviços → Adicionar integração → Claro Fibra**.
3. Informe o endereço local do modem, por exemplo `192.168.0.1`, sem `http://` nem barra final. Use as credenciais de administração do modem. A conta Minha Claro e a senha da rede Wi-Fi têm outras funções.

Abra o dispositivo **Modem Claro** e confira se **Coleta** está **Ativa**. Se o endereço ou o login mudar, use **Reconfigurar** no menu da integração.

## Sensores

| Grupo | Leituras disponíveis |
| --- | --- |
| Fibra | Potências recebida e enviada em dBm, temperatura, tensão, corrente do laser, registro na Claro e alerta de sinal |
| Internet | Conexão, IPv4 e IPv6 externos, DNS no atributo `dns` do IPv4 e indicação de CGNAT pela faixa `100.64.0.0/10` |
| Wi-Fi | Estado dos rádios de 2,4 e 5 GHz e sinal por aparelho em dBm |
| Aparelhos | Total conectado e contagens por cabo, 2,4 GHz e 5 GHz |
| Diagnóstico | Momento em que o modem ligou, estado da coleta e atributo `ultima_leitura` |

O alerta **Sinal da fibra** indica problema quando falta luz, falta a medição de recepção ou a potência recebida sai da faixa de −27 a −8 dBm. Essa é a faixa usada pela interface do firmware conhecido.

O sensor **Aparelhos conectados** contém a lista `aparelhos` com nome, MAC, IP, rede, porta, sinal, ruído e taxas de enlace, quando disponíveis. Essas taxas indicam a velocidade do enlace. O modem não fornece contadores de tráfego nessa interface. A integração evita a página que expõe a senha do Wi-Fi, por isso não mostra o nome da rede nem o canal.

## Solução de problemas

| Sintoma | O que fazer |
| --- | --- |
| A integração não aparece | Confira o caminho do manifesto, reinicie o Home Assistant e recarregue a página. |
| Coleta pausada | O modem pode ter cedido a sessão ao navegador. Os últimos valores continuam visíveis. Feche a página do modem e aguarde 10 minutos para a retomada. |
| Login recusado ou bloqueado | Verifique as credenciais antes de tentar outra vez. Três erros podem bloquear o acesso temporariamente. Se a senha mudou, siga o pedido de reautenticação. |
| Sem conexão | Verifique se o endereço está correto e se a rede do Home Assistant alcança o modem. |
| Resposta inesperada | Confira o modelo e o firmware. [Relate o erro](https://github.com/asleugim/ha-claro-fibra/issues/new/choose) com as versões e a mensagem revisada. |

## Privacidade

O Home Assistant guarda as credenciais na configuração da integração. Proteja a pasta de configuração e seus backups. Estados e atributos podem expor IPs, MACs e nomes de aparelhos em painéis, históricos e capturas de tela. Revise qualquer anexo antes de compartilhá-lo, inclusive diagnósticos.

Consulte a [política de segurança](SECURITY.md), o [guia de contribuição](CONTRIBUTING.md) e as [decisões técnicas](docs/desenho.md).

## Licença

[MIT](LICENSE).
