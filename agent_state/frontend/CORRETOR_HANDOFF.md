# CORRETOR_HANDOFF.md

Projeto: rmfacilities_v3
Branch: alfa
Papel: CORRETOR UI (Front-end do programa)
Escopo permitido de edicao: rmv-4.1/templates/, rmv-4.1/static/
Restricao: PROIBIDO mexer em app.py, ponto_module.py ou nfse_*.py, PROIBIDO git push, PROIBIDO commitar node_modules, PROIBIDO ler/expor .env, *.db, *.sqlite, *.tmp.
Identidade visual obrigatoria: fundo #0B1120, cards #0F172A, destaques #3B82F6, fonte Inter.

## Ultima entrega do corretor
- **CICLO_ID:** 006
- **DATA:** 2026-12-30 22:10
- **ARQUIVOS_ALTERADOS:** rmv-4.1/static/css/rm-mobile.css
- **PACOTES_INSTALADOS:** NENHUM
- **RESUMO_CORRECAO:** Adicionadas regras CSS de largura mínima por coluna (min-width) para tabela de matriz de permissões RBAC #perm-matrix (7 colunas: Área, Ver, Criar, Editar, Excluir, Aprovar, Export.) em app.html. A tabela estava em div overflow-x:auto/overflow-y:auto sem .tbl-wrap, sem larguras de coluna definidas para mobile. Segue o mesmo padrão das demais tabelas já corrigidas. Evita colunas comprimidas/illegíveis no scroll horizontal em mobile (< 480px).
- **STATUS_CORRECAO:** PRONTO_PARA_SUPERVISOR
