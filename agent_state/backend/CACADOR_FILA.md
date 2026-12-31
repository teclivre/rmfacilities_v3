# CACADOR_FILA.md

Projeto: rmfacilities_v3
Branch: alfa
Papel: CACADOR DE BUGS (Back-end do programa)
Escopo permitido de leitura: rmv-4.1/app.py, rmv-4.1/ponto_module.py, rmv-4.1/nfse_*.py, VERIFICACAO.md, LOG_AGENTES_BACKEND.md
Restricao: PROIBIDO editar codigo de negocio, instalar pacotes ou ler/expor .env, *.db, *.sqlite, *.tmp.

## Alvo ativo (atualizar a cada ciclo)
- **CICLO_ID:** 025
- **DATA:** 2026-12-31 01:32
- **ARQUIVO_ALVO:** rmv-4.1/app.py
- **BUG_DESCRICAO:** GestorFinanceiroLancamento.to_dict() (linha 5760-5763) silencia excecao ao calcular eh_futuro com localnow() — except Exception: d["eh_futuro"] = False sem log, falha de comparacao de datas cai em silencio total sem diagnostico
- **GRAVIDADE:** BAIXA
- **STATUS_FILA:** PRONTO_PARA_CORRETOR
- **REFERENCIA_HISTORICO:** f075a6e1 (ultimo commit back-end aprovado, nao repetido)
