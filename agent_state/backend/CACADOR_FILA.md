# CACADOR_FILA.md

Projeto: rmfacilities_v3
Branch: alfa
Papel: CACADOR DE BUGS (Back-end do programa)
Escopo permitido de leitura: rmv-4.1/app.py, rmv-4.1/ponto_module.py, rmv-4.1/nfse_*.py, VERIFICACAO.md, LOG_AGENTES_BACKEND.md
Restricao: PROIBIDO editar codigo de negocio, instalar pacotes ou ler/expor .env, *.db, *.sqlite, *.tmp.

## Alvo ativo (atualizar a cada ciclo)
- **CICLO_ID:** 027
- **DATA:** 2026-12-31 01:36
- **ARQUIVO_ALVO:** rmv-4.1/app.py
- **BUG_DESCRICAO:** FolhaPagamentoMensal.to_dict() (linha 5658-5661) silencia excecao ao parsear JSON de dados_json com json.loads — except Exception: d["dados"] = {} sem log, dados corrompidos no banco mascarados como dict vazio sem diagnostico
- **GRAVIDADE:** BAIXA
- **STATUS_FILA:** PRONTO_PARA_CORRETOR
- **REFERENCIA_HISTORICO:** f075a6e1 (ultimo commit back-end aprovado, nao repetido)
