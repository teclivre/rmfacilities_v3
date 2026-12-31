# CORRETOR_HANDOFF.md

Projeto: rmfacilities_v3
Branch: alfa
Papel: CORRETOR (Back-end do programa)
Escopo permitido de edicao: rmv-4.1/ponto_module.py, rmv-4.1/nfse_*.py, rmv-4.1/app.py (cirurgico), rmv-4.1/requirements.txt (se houver pacote novo no venv com --no-cache-dir)
Restricao: PROIBIDO mexer em templates/ ou static/, PROIBIDO git push, PROIBIDO ler/expor .env, *.db, *.sqlite, *.tmp.

## Ultima entrega do corretor
- **CICLO_ID:** 001
- **DATA:** 2026-12-30 21:13
- **ARQUIVOS_ALTERADOS:** rmv-4.1/ponto_module.py
- **PACOTES_INSTALADOS:** NENHUM
- **RESUMO_CORRECAO:** Promovido o log de falha de formato individual em _ponto_parse_data_hora de _log.debug para _log.warning, de modo que falhas de strptime fiquem visiveis em producao (bug de logging silencioso, gravidade baixa). Sem alteracao de comportamento de negocio.
- **STATUS_CORRECAO:** PRONTO_PARA_SUPERVISOR
