# CACADOR_FILA.md

Projeto: rmfacilities_v3
Branch: alfa
Papel: CACADOR DE BUGS (Back-end do programa)
Escopo permitido de leitura: rmv-4.1/app.py, rmv-4.1/ponto_module.py, rmv-4.1/nfse_*.py, VERIFICACAO.md, LOG_AGENTES_BACKEND.md
Restricao: PROIBIDO editar codigo de negocio, instalar pacotes ou ler/expor .env, *.db, *.sqlite, *.tmp.

## Alvo ativo (atualizar a cada ciclo)
- **CICLO_ID:** 007
- **DATA:** 2026-12-30 00:30
- **ARQUIVO_ALVO:** rmv-4.1/ponto_module.py
- **BUG_DESCRICAO:** api_ponto_escala_bulk_assign (linha 2108-2114) silencia excecao ao parsear ef.data_fim — except Exception define overlaps=True sem log, formato de data invalido em data_fim tratado como conflito silenciosamente sem diagnostico
- **GRAVIDADE:** BAIXA
- **STATUS_FILA:** PRONTO_PARA_CORRETOR
- **REFERENCIA_HISTORICO:** 275f4142 (ultimo commit back-end aprovado, nao repetido)
