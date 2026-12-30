# Verificação Colaborador Back-End

## STATUS: APROVADO

## ARQUIVOS: 
- rmv-4.1/app.py

## PACOTES_INSTALADOS: 
- nenhum

## MOTIVO:
Bug real identificado no fluxo do colaborador: a função `_app_ponto_max_marcacoes_dia` (app.py linha 28886) usava `localnow().date()` (hoje) para determinar a escala do dia e calcular o número esperado de marcações (4 com intervalo, 2 sem). Porém, essa função é chamada de `_app_ponto_resumo_dia` que recebe um parâmetro `data_ref` (a data consultada). Para consultas de dias passados ou futuros, o retorno era incorreto — sempre baseado na escala de hoje, não da data consultada.

**Impacto corrigido:** No histórico de ponto ou espelho mensal, dias com escala diferente de hoje (ex: folga no domingo, turno noturno em dia específico) agora mostram `max_marcacoes_dia` correto baseado na escala do dia consultado.

**Correção aplicada:** 
1. Adicionado parâmetro `data_ref` à função `_app_ponto_max_marcacoes_dia`
2. Substituído `localnow().date()` por `data_ref` na consulta de escala
3. Atualizada a chamada em `_app_ponto_resumo_dia` passando `data_ref`

## PROXIMO_ALVO:
Validar se há outras funções que usam `localnow().date()` indevidamente em vez do parâmetro de data da consulta (ex: `_app_ponto_max_marcacoes_dia` era a principal, verificar `_app_is_feriado_para_funcionario` etc).