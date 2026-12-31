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
- **STATUS_FASE:** BACKEND_ESTAVEL
- **STATUS_FILA:** CONCLUIDO
- **REFERENCIA_HISTORICO:** Ciclo 001 (_ponto_parse_data_iso, linha 639) aprovado c2641efb. Ciclo 002 (dias_semana_trabalho, linha 278) aprovado 275f4142. Nao ha mais bugs reais pendentes no escopo do colaborador.
