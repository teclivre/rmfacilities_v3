# CACADOR_FILA.md

Projeto: rmfacilities_v3
Branch: alfa
Papel: CACADOR DE BUGS (Back-end do programa)
Escopo permitido de leitura: rmv-4.1/app.py, rmv-4.1/ponto_module.py, rmv-4.1/nfse_*.py, VERIFICACAO.md, LOG_AGENTES_BACKEND.md
Restricao: PROIBIDO editar codigo de negocio, instalar pacotes ou ler/expor .env, *.db, *.sqlite, *.tmp.

## Alvo ativo (atualizar a cada ciclo)
- **CICLO_ID:** 057
- **DATA:** 2026-12-31 09:00
- **ARQUIVO_ALVO:** rmv-4.1/app.py
- **BUG_DESCRICAO:** _match_conf_level (linha 12934-12938) silencia excecao ao converter score para int — except Exception: s = 0 sem log, falha de conversao cai em silencio total mascarando dado invalido de confianca sem diagnostico
- **GRAVIDADE:** BAIXA
- **STATUS_FILA:** PRONTO_PARA_CORRETOR
- **REFERENCIA_HISTORICO:** 8b8d5cb7 (ultimo commit back-end aprovado, nao repetido)
