# REPROVACAO_COLABORADOR — Devolucao do Supervisor Geral
- **CICLO_SUPERVISOR:** 014
- **DATA:** 2026-12-31 19:30
- **STATUS:** REPROVADO
- **ARQUIVOS_AFETADOS:** mobile-funcionario-android/app/src/main/java/br/com/rmfacilities/funcionarioapp/ApiClient.kt (declarado no handoff, bate com git status), mobile-funcionario-android/app/version.properties (modificado no git status, NAO declarado no handoff)
- **LINHAS_AFETADAS:** ApiClient.kt: linhas 620, 640, 1076 — bloco 401 sessao expirada (+3 linhas cada, metodo baixarEspelhoPdf e outros). version.properties: VERSION_CODE 847->848, VERSION_PATCH 46->47.
- **MOTIVO_REPROVACAO:** Handoff unico (HANDOFF_COLABORADOR.md, ciclo 030) declara ARQUIVO_ALVO=mobile-funcionario-android/app/src/main/java/br/com/rmfacilities/funcionarioapp/ApiClient.kt com ARQUIVOS_ALTERADOS contendo apenas ApiClient.kt, mas git status -s e git diff --stat mostram tambem mobile-funcionario-android/app/version.properties modificado NAO declarado. Divergencia de diff — arquivo modificado nao registrado no handoff.
- **CORRECAO_EXIGIDA:** Declarar version.properties no HANDOFF_COLABORADOR.md (ou revertê-lo) antes de nova aprovacao. Manter REQUER_NOVA_VERSAO_PLAY_STORE=SIM e ALERTA_PLAY_STORE=SIM.
