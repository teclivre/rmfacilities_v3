# REPROVACAO_COLABORADOR — Devolucao do Supervisor Geral
- **CICLO_SUPERVISOR:** 009
- **DATA:** 2026-12-31 17:20
- **STATUS:** NENHUMA
- **ARQUIVOS_AFETADOS:** mobile-funcionario-android/app/src/main/java/br/com/rmfacilities/funcionarioapp/ApiClient.kt, mobile-funcionario-android/app/src/main/java/br/com/rmfacilities/funcionarioapp/MensagensActivity.kt, mobile-funcionario-android/app/version.properties (aprovado e commitado)
- **LINHAS_AFETADAS:** ApiClient.kt (tratamento 401 sessao expirada em 20+ metodos HTTP), MensagensActivity.kt (downloadMensagemArquivo nullable), version.properties (VERSION_CODE 845->847, VERSION_PATCH 44->46)
- **MOTIVO_REPROVACAO:** NENHUM — escopo aprovado e commitado (alfa(collab): ApiClient.kt, MensagensActivity.kt, version.properties). HANDOFF_COLABORADOR.md declara todos os 3 arquivos como ARQUIVOS_ALTERADOS, batendo com git status -s. Sem divergencia.
- **CORRECAO_EXIGIDA:** NENHUM. Manter REQUER_NOVA_VERSAO_PLAY_STORE=SIM e ALERTA_PLAY_STORE=SIM.
