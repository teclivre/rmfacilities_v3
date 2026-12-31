# CACADOR_FILA.md

Projeto: rmfacilities_v3
Branch: alfa
Papel: CACADOR DE BUGS (Back-end do aplicativo do colaborador)
Escopo permitido de leitura: rmv-4.1/ponto_module.py, modulos e rotas de ponto/colaborador, rmv-4.1/app.py, VERIFICACAO_COLABORADOR_BE.md, LOG_AGENTES_COLABORADOR_BE.md
Restricao: PROIBIDO editar codigo de negocio, instalar pacotes ou ler/expor .env, *.db, *.sqlite, *.tmp.

## Alvo ativo (atualizar a cada ciclo)
- **CICLO_ID:** 001
- **DATA:** 2026-12-30 23:30
- **ARQUIVO_ALVO:** rmv-4.1/ponto_module.py
- **BUG_DESCRICAO:** _ponto_parse_data_iso (linha 639) silencia falha de parse de data ISO (YYYY-MM-DD) com return None sem logar, usada em férias/demissão/afastamento do funcionário — datas inválidas passam despercebidas sem diagnóstico
- **GRAVIDADE:** BAIXA
- **STATUS_FASE:** EM_ANDAMENTO
- **STATUS_FILA:** PRONTO_PARA_CORRETOR
- **REFERENCIA_HISTORICO:** Nao repete ciclos ja aprovados do back-end geral (ccbe7070 cobriu _ponto_parse_data_ref/_ponto_parse_data_hora; _ponto_parse_data_iso ainda nao coberto)
