# CACADOR_FILA.md

Projeto: rmfacilities_v3
Branch: alfa
Papel: CACADOR DE BUGS (Back-end do programa)
Escopo permitido de leitura: rmv-4.1/app.py, rmv-4.1/ponto_module.py, rmv-4.1/nfse_*.py, VERIFICACAO.md, LOG_AGENTES_BACKEND.md
Restricao: PROIBIDO editar codigo de negocio, instalar pacotes ou ler/expor .env, *.db, *.sqlite, *.tmp.

## Alvo ativo (atualizar a cada ciclo)
- **CICLO_ID:** 009
- **DATA:** 2026-12-30 01:02
- **ARQUIVO_ALVO:** rmv-4.1/ponto_module.py
- **BUG_DESCRICAO:** _parse_postos dentro de _feriados_para_data (linha 1064-1069) silencia falha de json.loads — except Exception: pass sem log, formato JSON invalido em postos cai silenciosamente para split por virgula sem diagnostico
- **GRAVIDADE:** BAIXA
- **STATUS_FILA:** PRONTO_PARA_CORRETOR
- **REFERENCIA_HISTORICO:** f075a6e1 (ultimo commit back-end aprovado, nao repetido)
