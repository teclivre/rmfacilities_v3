# REPROVACAO_COLABORADOR — Devolucao do Supervisor Geral
- **CICLO_SUPERVISOR:** 020
- **DATA:** 2026-12-31 23:30
- **STATUS:** REPROVADO
- **ARQUIVOS_AFETADOS:** mobile-funcionario-android/app/src/main/java/.../SolicitacaoCorrecaoPontoActivity.kt (declarado no handoff, bate com git status), mobile-funcionario-android/app/src/main/java/.../ActionRetryQueue.kt (NAO declarado), mobile-funcionario-android/app/src/main/java/.../ApiClient.kt (NAO declarado), mobile-funcionario-android/app/version.properties (NAO declarado)
- **LINHAS_AFETADAS:** SolicitacaoCorrecaoPontoActivity.kt: linha 290 — excecao para tipo "marcacao_faltando" na validacao de horarioCorreto (+1 condicao). ActionRetryQueue.kt: logica de retry com backoff (37 linhas). ApiClient.kt: tratamento 401 sessao expirada (22 linhas). version.properties: VERSION_CODE 847->848, VERSION_PATCH 46->47.
- **MOTIVO_REPROVACAO:** Handoff unico (HANDOFF_COLABORADOR.md, ciclo 046) declara ARQUIVO_ALVO=SolicitacaoCorrecaoPontoActivity.kt como unico ARQUIVO_ALTERADO, mas git status -s e git diff --stat mostram tambem ActionRetryQueue.kt, ApiClient.kt e version.properties modificados NAO declarados. Divergencia de diff — arquivos modificados nao registrados no handoff.
- **CORRECAO_EXIGIDA:** Declarar ActionRetryQueue.kt, ApiClient.kt e version.properties no HANDOFF_COLABORADOR.md (ou revertê-los) antes de nova aprovacao. REQUER_NOVA_VERSAO_PLAY_STORE=SIM — ALERTA_PLAY_STORE=SIM pois ActionRetryQueue.kt, ApiClient.kt e version.properties estao modificados (exigem nova versao na Google Play).
