# CACADOR_FILA.md

Projeto: rmfacilities_v3
Branch: alfa
Papel: CACADOR DE BUGS UI (Front-end do programa)
Escopo permitido de leitura: rmv-4.1/templates/, rmv-4.1/static/, VERIFICACAO_UI.md, LOG_AGENTES_FRONTEND.md
Restricao: PROIBIDO editar codigo de negocio, instalar pacotes ou ler/expor .env, *.db, *.sqlite, *.tmp.
Identidade visual de referencia: fundo #0B1120, cards #0F172A, destaques #3B82F6, fonte Inter.

## Alvo ativo (atualizar a cada ciclo)
- **CICLO_ID:** 010
- **DATA:** 2026-12-31 00:25
- **ARQUIVO_ALVO:** rmv-4.1/static/css/rm-mobile.css
- **BUG_DESCRICAO:** Tabela de itens de uniforme em rmv-4.1/templates/app_3.html (linha 2444) usa style="min-width:600px" dentro de div style="overflow-x:auto;margin-bottom:8px" (nao .tbl-wrap), SEM regras de largura minima por coluna para mobile (< 480px) no @media (max-width: 480px) do rm-mobile.css. Nao estao cobertas por nenhuma regra @media existente — colunas (Descricao do item, Tipo/Cor, Qtde, Tamanho) ficam comprimidas/ilegiveis em telas estreitas.
- **GRAVIDADE:** MEDIA
- **STATUS_FILA:** PRONTO_PARA_CORRETOR
- **REFERENCIA_HISTORICO:** Nao repete ajuste ja aprovado — ciclos 001-009 corrigiram tabelas .tabela, #epi-tabela/#vt-tabela, class="t" de conciliacao/cobrancas, planilha de custo, #perm-matrix, #fp-previa-tb, .svc-tbl e docs-pane-candidatos; tabela de itens de uniforme em app_3.html ainda sem regras CSS de coluna para mobile
