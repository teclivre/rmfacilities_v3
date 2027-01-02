# REPROVACAO_FRONTEND — Devolucao do Supervisor Geral
- **CICLO_SUPERVISOR:** 058
- **DATA:** 2027-01-02 08:30
- **STATUS:** NENHUMA
- **ARQUIVOS_AFETADOS:** rmv-4.1/templates/app.html (funcoes api() linha 5162 e apiForm() linha 5178)
- **LINHAS_AFETADAS:** 2 linhas alteradas (4 insercoes, 2 remocoes), mesma contagem de linhas
- **MOTIVO_REPROVACAO:** NENHUM — escopo aprovado. HANDOFF_UI.md (ciclo 056, colaborador_ui / escopo fiscal_nfse) declara STATUS_CORRECAO=PRONTO_PARA_SUPERVISOR, ARQUIVO_ALVO=rmv-4.1/templates/app.html, ARQUIVOS_ALTERADOS=rmv-4.1/templates/app.html. O git diff confere com o handoff: api() e apiForm() agora sempre incluem o codigo de status HTTP no erro quando a resposta nao e OK (se d.erro existir vira 'HTTP <status>: <mensagem>'; senao {erro:'Erro HTTP <status>'}). Nenhum contrato de API alterado (mesmo tipo de retorno). Padrao visual RM preservado. Modernizacao gradual do app.html sem quebrar contratos de API. Botoes/CTAs mantidos (type="button", sem onclick morto).
- **CORRECAO_EXIGIDA:** NENHUM.
