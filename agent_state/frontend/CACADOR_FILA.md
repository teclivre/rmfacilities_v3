# CACADOR_FILA.md

Projeto: rmfacilities_v3
Branch: alfa
Papel: CACADOR DE BUGS UI (Front-end do programa)
Escopo permitido de leitura: rmv-4.1/templates/, rmv-4.1/static/, VERIFICACAO_UI.md, LOG_AGENTES_FRONTEND.md
Restricao: PROIBIDO editar codigo de negocio, instalar pacotes ou ler/expor .env, *.db, *.sqlite, *.tmp.
Identidade visual de referencia: fundo #0B1120, cards #0F172A, destaques #3B82F6, fonte Inter.

## Alvo ativo (atualizar a cada ciclo)
- **CICLO_ID:** 027
- **DATA:** 2026-12-31 02:10
- **ARQUIVO_ALVO:** rmv-4.1/static/css/rm-mobile.css
- **BUG_DESCRICAO:** Tabela #tb-benef-pp (Beneficio Premio Produtividade) em rmv-4.1/templates/app_3.html (div id="ben-pane-pp" class="tbl-wrap", tabela class="tbl" com 8 colunas: check, Matricula, Colaborador, Posto, Empresa, Teve falta?, Premio Produtividade (R$), Total (mensal)), SEM regras de largura minima por coluna para mobile (< 480px) no @media (max-width: 480px) do rm-mobile.css. Nao estao cobertas por nenhuma regra @media existente — colunas ficam comprimidas/ilegiveis em telas estreitas. [Corrigido em ciclo 027 — adicionadas regras min-width por coluna para #ben-pane-pp table.tbl]
- **GRAVIDADE:** MEDIA
- **STATUS_FILA:** PRONTO_PARA_CORRETOR
- **REFERENCIA_HISTORICO:** Nao repete ajuste ja aprovado — ciclos 001-025 corrigiram tabelas .tabela, #epi-tabela/#vt-tabela, class="t" de conciliacao/cobrancas, planilha de custo, #perm-matrix, #fp-previa-tb, .svc-tbl, docs-pane-candidatos, itens de uniforme, #tb-ponto-dia, #gf-tb-folha, #tb-cli, #tb-conciliacao, #tb-cob-log, #tbl-painel-ass, #tb-op-postos, #tb-faturamento, #tb-despesas, #tb-ben-periodo, #tb-usr, #tb-benef-ativos, #tb-benef-vt, #tb-benef-vr e #tb-benef-va; Ajuste de responsividade para tabela #tb-benef-pp (Premio Produtividade), 8 colunas em mobile < 480px. Follow-up do ciclo 025 (#tb-benef-va) e ciclo 026 padrao. Regras adicionadas em rm-mobile.css seguindo padrao #ben-pane-ativos, #ben-pane-vr, #ben-pane-va. Aprovao supervisor pendente.
