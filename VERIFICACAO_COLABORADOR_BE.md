# Verificação Colaborador Back-End

## STATUS: APROVADO

## ARQUIVOS: 
- rmv-4.1/app.py

## PACOTES_INSTALADOS: 
- nenhum

## MOTIVO:
Bug real identificado no fluxo do colaborador: o endpoint `/api/app/funcionario/me/ponto/resumo-mes` (app.py linha 29890) retornava totais de horas trabalhadas, esperadas e saldo, mas **não agregava totais de adicional noturno (`total_noturno_min`, `total_noturno_fmt`) nem intervalo intrajornada (`total_intrajornada_min`, `total_intrajornada_fmt`)**. O colaborador em turno noturno não conseguia ver o resumo mensal do adicional noturno no endpoint leve.

**Impacto corrigido:** Colaboradores em turno noturno agora veem o total mensal de horas noturnas (`total_noturno_min`, `total_noturno_fmt`) e intervalo intrajornada (`total_intrajornada_min`, `total_intrajornada_fmt`) no resumo do mês corrente.

**Correção aplicada:** Adicionada agregação de `noturno_min` e `intrajornada_min` no loop do endpoint `api_app_ponto_resumo_mes` e retorno dos 4 novos campos no JSON:
- `total_noturno_min`: total de minutos de adicional noturno no mês
- `total_noturno_fmt`: formato HH:MM do total noturno
- `total_intrajornada_min`: total de minutos de intervalo intrajornada no mês
- `total_intrajornada_fmt`: formato HH:MM do total intrajornada

## PROXIMO_ALVO:
Validar se o endpoint `/api/app/funcionario/me/ponto/historico` também precisa expor noturno e intrajornada por dia.