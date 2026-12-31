# REPROVACAO_COLABORADOR — Devolucao do Supervisor Geral
- **CICLO_SUPERVISOR:** 016
- **DATA:** 2026-12-31 20:45
- **STATUS:** REPROVADO
- **ARQUIVOS_AFETADOS:** mobile-funcionario-android/app/src/main/java/.../ApiClient.kt (declarado no handoff, bate com git status), mobile-funcionario-android/app/src/main/java/.../ActionRetryQueue.kt (NAO declarado), mobile-funcionario-android/app/version.properties (NAO declarado)
- **LINHAS_AFETADAS:** ApiClient.kt: linha 689-691 — bloco 401 sessao expirada no assinarDocumento (+2 linhas). ActionRetryQueue.kt: logica de retry com tentativas sucessivas e backoff (37 linhas alteradas). version.properties: VERSION_CODE 847->848, VERSION_PATCH 46->47.
- **MOTIVO_REPROVACAO:** Handoff unico (HANDOFF_COLABORADOR.md, ciclo 035) declara ARQUIVO_ALVO=mobile-funcionario-android/app/src/main/java/.../ApiClient.kt com ARQUIVOS_ALTERADOS contendo apenas ApiClient.kt, mas git status -s e git diff --stat mostram tambem ActionRetryQueue.kt e version.properties modificados NAO declarados. Divergencia de diff — arquivos modificados nao registrados no handoff.
- **CORRECAO_EXIGIDA:** Declarar ActionRetryQueue.kt e version.properties no HANDOFF_COLABORADOR.md (ou revertê-los) antes de nova aprovacao. REQUER_NOVA_VERSAO_PLAY_STORE=SIM — ALERTA_PLAY_STORE=SIM pois ActionRetryQueue.kt, ApiClient.kt e version.properties estao modificados (exigem nova versao na Google Play).
