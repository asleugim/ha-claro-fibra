# Como contribuir

Relatos de compatibilidade, correções e melhorias de documentação são bem-vindos. Para relatar uma falha, informe as versões do Home Assistant e da integração, o modelo, o firmware e os passos para reproduzir o problema. Para vulnerabilidades, siga [SECURITY.md](SECURITY.md).

## Desenvolvimento

Clone o repositório ou seu fork e crie uma branch para a mudança. Com Bash e Docker para contêineres Linux, execute o script de testes na raiz do projeto.

```bash
bash testar.sh
```

A primeira execução baixa a imagem do Home Assistant e instala as dependências. O script monta o projeto em modo de leitura e executa Ruff e pytest. O servidor de testes usa a interface local de loopback. Nenhum teste precisa do modem físico ou de credenciais reais.

Para verificar apenas o estilo e a formatação, use o Ruff 0.17.8 com Python 3.14.

```bash
ruff check .
ruff format --check .
```

A base do [Dockerfile de testes](Dockerfile.testes) é o Home Assistant 2026.12.3. O pacote de testes 0.13.375 acompanha o Home Assistant 2026.10.4. O ajuste de importação dentro da imagem cobre essa diferença. Revise a necessidade desse ajuste ao atualizar as versões.

## Onde fazer mudanças

| Arquivo em `custom_components/claro_fibra/` | Responsabilidade |
| --- | --- |
| `modem.py` | Cliente HTTP, autenticação, leitura e interpretação dos dados |
| `coordinator.py` | Frequência das leituras, pausa e recuperação de sessão |
| `__init__.py` e `config_flow.py` | Ciclo de vida, configuração, reconfiguração e reautenticação |
| `entity.py`, `sensor.py` e `binary_sensor.py` | Dispositivo, estados e atributos |
| `diagnostics.py` | Ocultação de informações da rede nos diagnósticos |
| `translations/` e `icons.json` | Textos em português e inglês e ícones das entidades |

Consulte as [decisões técnicas](docs/desenho.md) antes de alterar as consultas ao modem.

## Antes de abrir um pull request

- Mantenha a integração somente leitura. Evite consultas que retornem senhas ou alterem configurações.
- Reproduza falhas com dados fictícios em `tests/modem_falso.py`. Cubra o cliente em `tests/test_modem.py` e o comportamento no Home Assistant em `tests/test_integracao.py`.
- Para novos campos, confira o diagnóstico e o histórico. Se incluir textos, atualize `pt-BR.json` e `en.json`.
- Rode os testes, revise `git diff` e descreva o resultado no pull request. Informe o que não conseguiu validar.

## Publicação de versões

1. Confira se a versão em `manifest.json` corresponde à versão a publicar e documente mudanças de instalação.
2. Verifique se o repositório público tem Issues habilitadas, descrição e tópicos como `home-assistant`, `hacs`, `claro-fibra` e `huawei`. Ative o [relato privado de vulnerabilidades](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/configure-vulnerability-reporting/configure-for-a-repository).
3. Confira os resultados dos testes, Hassfest e HACS no GitHub Actions e valide a instalação como [repositório personalizado](https://www.hacs.xyz/docs/faq/custom_repositories/).
4. Ao criar uma release, use uma tag correspondente à versão, como `v1.0.3`, e descreva as alterações. A [estrutura padrão do HACS](https://www.hacs.xyz/docs/publish/integration/) dispensa um ZIP de release personalizado.
