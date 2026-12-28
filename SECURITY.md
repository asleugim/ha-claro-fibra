# Segurança e privacidade

## Como comunicar uma vulnerabilidade

Use o [formulário privado de segurança do GitHub](https://github.com/asleugim/ha-claro-fibra/security/advisories/new). Se estiver indisponível, abra uma issue pedindo um canal privado de contato e omita os detalhes da falha.

No relato privado, descreva o impacto, as versões envolvidas e como reproduzir o problema com dados fictícios. Nunca envie credenciais reais, cookies, tokens, backups ou capturas brutas de rede.

## Dados tratados pela integração

- A autenticação e a coleta usam HTTP na rede local. A codificação Base64 da senha não protege o tráfego contra leitura. Use a integração em uma rede confiável e confirme o endereço do modem.
- O Home Assistant armazena as credenciais. Restrinja o acesso à configuração, aos backups e aos painéis.
- O diagnóstico da integração oculta endereço, usuário, senha, MACs, nomes dos aparelhos, IPs e DNS. Ainda inclui modelo, versões, horário e medições. Revise o conteúdo antes de compartilhá-lo.
- Estados, atributos, identificadores de entidades, registros e capturas de tela podem conter dados da rede. A ocultação do diagnóstico não se aplica a essas outras fontes.

Se publicar um segredo por engano, troque a credencial exposta, encerre as sessões afetadas e remova o material compartilhado assim que possível.
