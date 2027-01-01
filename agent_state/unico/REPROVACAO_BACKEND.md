# REPROVACAO_BACKEND — Devolucao do Supervisor Geral
- **CICLO_SUPERVISOR:** 038
- **DATA:** 2027-01-01 09:30
- **STATUS:** NENHUMA
- **ARQUIVOS_AFETADOS:** ponto_module.py (backend suporte mobile ponto), mobile-funcionario-android/app/src/main/java/.../ApiClient.kt, mobile-funcionario-android/app/src/main/java/.../FcmService.kt, mobile-funcionario-android/app/src/main/java/.../ActionRetryQueue.kt, mobile-funcionario-android/app/src/main/java/.../SolicitacaoCorrecaoPontoActivity.kt, mobile-funcionario-android/app/version.properties
- **LINHAS_AFETADAS:** ponto_module.py: guards `if not funcionario`, `funcionario and`, `timedelta(hours=3)`, try/except int(); ApiClient.kt: +401 guards em 7 endpoints; FcmService.kt: linha 122 null safety; ActionRetryQueue.kt: try/catch IllegalStateException; SolicitacaoCorrecaoPontoActivity.kt: linha 290 `marcacao_faltando`; version.properties: VERSION_CODE 848->849, VERSION_PATCH 47->48
- **MOTIVO_REPROVACAO:** NENHUM — escopo aprovado. HANDOFF.md (ciclo 050, mobile_backend) declara STATUS_CORRECAO=PRONTO_PARA_SUPERVISOR, ARQUIVO_ALVO=bate com git status -s e git diff --stat. py_compile OK. REQUER_NOVA_VERSAO_PLAY_STORE=SIM. Commit autorizado.
- **CORRECAO_EXIGIDA:** NENHUM.
