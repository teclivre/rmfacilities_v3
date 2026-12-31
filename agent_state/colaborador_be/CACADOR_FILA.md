# CACADOR_FILA.md

Projeto: rmfacilities_v3
Branch: alfa
Papel: CACADOR DE BUGS (Back-end do aplicativo do colaborador)
Escopo permitido de leitura: rmv-4.1/ponto_module.py, modulos e rotas de ponto/colaborador, rmv-4.1/app.py, VERIFICACAO_COLABORADOR_BE.md, LOG_AGENTES_COLABORADOR_BE.md
Restricao: PROIBIDO editar codigo de negocio, instalar pacotes ou ler/expor .env, *.db, *.sqlite, *.tmp.

## Alvo ativo (atualizar a cada ciclo)
- **CICLO_ID:** 002
- **DATA:** 2026-12-30 23:55
- **ARQUIVO_ALVO:** rmv-4.1/ponto_module.py
- **BUG_DESCRICAO:** parse de dias_semana_trabalho (linha 278) silencia valores inválidos na configuração de escala com except Exception: pass sem logar — dias inválidos são ignorados silenciosamente, afetando o cálculo de escala do colaborador sem diagnóstico
- **GRAVIDADE:** BAIXA
- **STATUS_FASE:** EM_ANDAMENTO
- **STATUS_FILA:** PRONTO_PARA_CORRETOR
- **REFERENCIA_HISTORICO:** Nao repete ciclo 001 do colaborador (_ponto_parse_data_iso, ja aprovado c2641efb) nem ciclos do back-end geral (linha 278 nao coberta por nenhum commit aprovado)
