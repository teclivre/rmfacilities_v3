# REPROVACAO_COLABORADOR — Devolucao do Supervisor Geral
- **CICLO_SUPERVISOR:** 015
- **DATA:** 2026-12-31 19:45
- **STATUS:** REPROVADO
- **ARQUIVOS_AFETADOS:** rmv-4.1/ponto_module.py (declarado no handoff, bate com git status), mobile-funcionario-android/app/src/main/java/.../ApiClient.kt (NAO declarado), mobile-funcionario-android/app/version.properties (NAO declarado)
- **LINHAS_AFETADAS:** ponto_module.py linhas 1297-1305 (regra HE minima 60 min em he_50_min e he_100_min). ApiClient.kt: linhas 620, 640, 1076 — bloco 401 sessao expirada (+3 linhas cada). version.properties: VERSION_CODE 847->848, VERSION_PATCH 46->47.
- **MOTIVO_REPROVACAO:** Handoff unico (HANDOFF_COLABORADOR.md, ciclo 032) declara ARQUIVO_ALVO=rmv-4.1/ponto_module.py com ARQUIVOS_ALTERADOS contendo apenas ponto_module.py, mas git status -s e git diff --stat mostram tambem ApiClient.kt e version.properties modificados NAO declarados. Divergencia de diff — arquivos modificados nao registrados no handoff.
- **CORRECAO_EXIGIDA:** Declarar ApiClient.kt e version.properties no HANDOFF_COLABORADOR.md (ou revertê-los) antes de nova aprovacao. REQUER_NOVA_VERSAO_PLAY_STORE=NAO neste ciclo, mas ALERTA_PLAY_STORE=SIM pois ApiClient.kt e version.properties estao modificados (exigem nova versao na Google Play).
