# CORRETOR_HANDOFF.md

Projeto: rmfacilities_v3
Branch: alfa
Papel: CORRETOR UI (Front-end do programa)
Escopo permitido de edicao: rmv-4.1/templates/, rmv-4.1/static/
Restricao: PROIBIDO mexer em app.py, ponto_module.py ou nfse_*.py, PROIBIDO git push, PROIBIDO commitar node_modules, PROIBIDO ler/expor .env, *.db, *.sqlite, *.tmp.
Identidade visual obrigatoria: fundo #0B1120, cards #0F172A, destaques #3B82F6, fonte Inter.

## Ultima entrega do corretor
- **CICLO_ID:** 021
- **DATA:** 2026-12-31 01:20
- **ARQUIVOS_ALTERADOS:** rmv-4.1/static/css/rm-mobile.css
- **PACOTES_INSTALADOS:** NENHUM
- **RESUMO_CORRECAO:** Adicionadas regras CSS de largura mínima por coluna (min-width) para tabela de Usuários #tb-usr (6 colunas: Nome, E-mail, Telefone, Perfil, Status, Ações) em app.html. Usa seletor ancestral #pg-usuarios table.tbl. Segue o mesmo padrão das demais tabelas já corrigidas. Evita colunas comprimidas/illegíveis no scroll horizontal em mobile (< 480px).
- **STATUS_CORRECAO:** PRONTO_PARA_SUPERVISOR
