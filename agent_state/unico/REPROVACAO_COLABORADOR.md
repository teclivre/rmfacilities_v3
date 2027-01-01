# REPROVACAO_COLABORADOR — Devolucao do Supervisor Geral
- **CICLO_SUPERVISOR:** 018
- **DATA:** 2026-12-31 21:45
- **STATUS:** REPROVADO
- **ARQUIVOS_AFETADOS:** rmv-4.1/app.py (declarado no handoff, bate com git status), mobile-funcionario-android/app/src/main/java/.../ActionRetryQueue.kt (NAO declarado), mobile-funcionario-android/app/src/main/java/.../ApiClient.kt (NAO declarado), mobile-funcionario-android/app/version.properties (NAO declarado)
- **LINHAS_AFETADAS:** app.py: linha 29209 (`int(round(segundos_total / 60.0))` → `segundos_total // 60`) e bloco escala noturna ciclo 040. ActionRetryQueue.kt: logica de retry com backoff (37 linhas). ApiClient.kt: tratamento 401 sessao expirada (22 linhas). version.properties: VERSION_CODE 847->848, VERSION_PATCH 46->47.
- **MOTIVO_REPROVACAO:** Handoff unico (HANDOFF_COLABORADOR.md, ciclo 041) declara ARQUIVO_ALVO=rmv-4.1/ponto_module.py com ARQUIVOS_ALTERADOS contendo apenas ponto_module.py, mas git status -s e git diff --stat mostram rmv-4.1/app.py, ActionRetryQueue.kt, ApiClient.kt e version.properties modificados NAO declarados. Divergencia de diff — arquivos modificados nao registrados no handoff.
- **CORRECAO_EXIGIDA:** Declarar app.py, ActionRetryQueue.kt, ApiClient.kt e version.properties no HANDOFF_COLABORADOR.md (ou revertê-los) antes de nova aprovacao. REQUER_NOVA_VERSAO_PLAY_STORE=NAO, mas ALERTA_PLAY_STORE=SIM pois ActionRetryQueue.kt, ApiClient.kt e version.properties estao modificados (exigem nova versao na Google Play).
