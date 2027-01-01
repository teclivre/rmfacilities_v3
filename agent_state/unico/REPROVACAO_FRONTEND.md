# REPROVACAO_FRONTEND — Devolucao do Supervisor Geral
- **CICLO_SUPERVISOR:** 025
- **DATA:** 2027-01-01 03:00
- **STATUS:** REPROVADO
- **ARQUIVOS_AFETADOS:** rmv-4.1/templates/coletivo_ponto.html (declarado no HANDOFF_UI.md ciclo 043, bate com git status), rmv-4.1/templates/cadastro_candidato.html (NAO declarado no HANDOFF_UI.md, modificado no git status)
- **LINHAS_AFETADAS:** coletivo_ponto.html: linha 21 — html,body background:radial-gradient(...) -> background:var(--bg) (#0B1120 solido), tema RM preservado (1 insercao, 1 delecao). cadastro_candidato.html: tema RM modernizacao (71 linhas alteradas).
- **MOTIVO_REPROVACAO:** HANDOFF_UI.md (ciclo 043) declara ARQUIVO_ALVO=rmv-4.1/templates/coletivo_ponto.html como unico ARQUIVO_ALTERADO, mas git status -s e git diff --stat mostram tambem rmv-4.1/templates/cadastro_candidato.html modificado NAO declarado. Divergencia handoff vs git status -s / git diff --stat. SUPERVISOR_VEREDITO.md (frontend) APROVADO (ciclo 031): duplicacao CSS #ben-pane-pp inexistente. SELETORES_OK=SIM, JINJA_OK=SIM, HTML_TAGS_OK=SIM.
- **CORRECAO_EXIGIDA:** Declarar cadastro_candidato.html no HANDOFF_UI.md com ARQUIVOS_ALTERADOS e LINHAS_ALTERADAS corretos (ou reverter cadastro_candidato.html) antes de nova aprovacao. EVIDENCIA_ACHADO: varredura agressiva encontrou desvio real em coletivo_ponto.html linha 21 (radial-gradient) já corrigido; sem IDs CSS duplicados, Jinja balanceado, handlers OK.
- **FILA_MODERNIZACAO_UI:** coletivo_ponto.html e cadastro_candidato.html ja estao [x] (markup moderno concluido). Nenhum item revertido para [ ] neste ciclo.