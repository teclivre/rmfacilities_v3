# CACADOR_FILA.md

Projeto: rmfacilities_v3
Branch: alfa
Papel: CACADOR DE BUGS UI (Front-end do programa)
Escopo permitido de leitura: rmv-4.1/templates/, rmv-4.1/static/, VERIFICACAO_UI.md, LOG_AGENTES_FRONTEND.md
Restricao: PROIBIDO editar codigo de negocio, instalar pacotes ou ler/expor .env, *.db, *.sqlite, *.tmp.
Identidade visual de referencia: fundo #0B1120, cards #0F172A, destaques #3B82F6, fonte Inter.

## Alvo ativo (atualizar a cada ciclo)
- **CICLO_ID:** 001
- **DATA:** 2026-12-30 21:45
- **ARQUIVO_ALVO:** rmv-4.1/static/css/rm-mobile.css
- **BUG_DESCRICAO:** Tabelas financeiras (faturamento e despesas) em rmv-4.1/templates/app_3.html usam classe .tabela sem qualquer regra CSS de largura mínima por coluna para mobile (< 480px). Elas possuem apenas min-width fixo inline (900px e 800px) sem larguras mínimas por coluna, deixando colunas comprimidas e potencialmente ilegíveis em telas estreitas. Diferentemente de todas as tabelas de RH (funcionários, candidatos, férias, exportação, jornada, escalas, feriados, auditoria, painel do dia, painel assinatura, logs) que já possuem regras dentro de @media (max-width: 480px) no mesmo arquivo CSS.
- **GRAVIDADE:** MEDIA
- **STATUS_FILA:** PRONTO_PARA_CORRETOR
- **REFERENCIA_HISTORICO:** Nao repete ajuste ja aprovado em VERIFICACAO_UI.md — tabelas de RH ja corrigidas em ciclos anteriores; tabelas financeiras (.tabela) ainda sem regras CSS de coluna para mobile
