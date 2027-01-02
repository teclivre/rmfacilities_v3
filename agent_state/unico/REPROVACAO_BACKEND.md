# REPROVACAO_BACKEND — Devolucao do Supervisor Geral
- **CICLO_SUPERVISOR:** 061
- **DATA:** 2027-01-02 12:00
- **STATUS:** REPROVADO
- **ARQUIVOS_AFETADOS:** rmv-4.1/app.py (835 inscricoes na working tree, nao commitadas)
- **LINHAS_AFETADAS:** 835 inscricoes (via git diff --stat: rmv-4.1/app.py | 835 +++++...)
- **MOTIVO_REPROVACAO:** Divergencia de diff grave. HANDOFF.md (ciclo 119, fiscal_envio_nfse) declara STATUS_CORRECAO=PRONTO_PARA_SUPERVISOR com ARQUIVO_ALVO=rmv-4.1/app.py e LINHAS_ALTERADAS de apenas ~10 linhas (try/except em _nfse_homologacao_processar, linha 4082). O git diff real mostra 835 inscricoes incluindo: (1) remocao do bloqueio 409 de emissao_automatica em api_cobranca_faturamento_enviar, (2) adicao de _nfse_emitir_automatico apos envio de faturamento, (3) ~805 linhas de novas funcoes _nfse_emitir_certificado, _nfse_emitir_contexto, _nfse_emitir_automatico e (4) novos endpoints de emissao de NFS-e em producao (/nfse/emitir, /nfse/situacao, /nfse/cancelar, /nfse/emitir-automatico, /nfse/xml/<id>). Isso eh vazamento de escopo e mudanca nao aprovada/nao declarada. py_compile OK (sintaxe valida), mas a divergencia de diff invalida a aprovacao.
- **CORRECAO_EXIGIDA:** Reverter as 835 inscricoes nao declaradas de app.py, mantendo apenas o try/except em _nfse_homologacao_processar (ja commitado no ciclo 059). Ou submeter um novo HANDOFF declarando corretamente todas as 835 linhas e a nova funcionalidade de emissao de NFS-e em producao para analise do supervisor. Nao commitar app.py neste ciclo.
