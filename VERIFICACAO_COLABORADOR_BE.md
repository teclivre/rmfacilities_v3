# Verificação Colaborador Back-End

## STATUS: APROVADO

## ARQUIVOS: 
- rmv-4.1/app.py

## PACOTES_INSTALADOS: 
- nenhum

## MOTIVO:
Bug real identificado no fluxo do colaborador: o endpoint `/api/app/funcionario/me/ponto/espelho/dados` (app.py linha 29796) chama `_app_ponto_resumo_dia` que agora calcula `noturno_min`, `noturno_fmt`, `intrajornada_min`, `intrajornada_fmt`, mas **não expunha esses campos na resposta JSON**. O colaborador não conseguia ver adicional noturno nem intervalo intrajornada no espelho mensal.

**Impacto corrigido:** Colaboradores em turno noturno agora veem suas horas noturnas (`noturno_min`, `noturno_fmt`) e intervalo intrajornada (`intrajornada_min`, `intrajornada_fmt`) por dia no espelho mensal do app, permitindo conferência completa.

**Correção aplicada:** Adicionados os 4 campos novos no objeto `dias` do retorno do endpoint `api_app_ponto_espelho_dados_me`:
- `noturno_min`: minutos de adicional noturno no dia
- `noturno_fmt`: formato HH:MM do adicional noturno
- `intrajornada_min`: minutos de intervalo intrajornada gozado
- `intrajornada_fmt`: formato HH:MM do intervalo intrajornada

## PROXIMO_ALVO:
Validar se o endpoint `/api/app/funcionario/me/ponto/resumo-mes` também precisa agregar totais de noturno e intrajornada para o resumo leve do mês corrente.