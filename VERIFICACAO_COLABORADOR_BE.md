# Verificação Colaborador Back-End

## STATUS: APROVADO

## ARQUIVOS: 
- rmv-4.1/app.py

## PACOTES_INSTALADOS: 
- nenhum

## MOTIVO:
Bug real identificado no fluxo do colaborador: o endpoint `/api/app/funcionario/me/ponto/resumo-mes` (app.py linha 29958) agregava totais de horas trabalhadas, esperadas, noturno e intrajornada, mas **NÃO agregava totais de horas extras (HE 50% e HE 100%)**. A função `_app_ponto_resumo_dia` agora retorna esses campos (`he_50_min`, `he_100_min`, etc.), mas o endpoint de resumo mensal não os somava.

**Impacto corrigido:** Colaboradores agora conseguem ver o total mensal de horas extras (HE 50% e HE 100%) no resumo leve do mês corrente.

**Correção aplicada:** Adicionada agregação de `he_50_min` e `he_100_min` no loop do endpoint `api_app_ponto_resumo_mes` e retorno dos 4 novos campos no JSON:
- `total_he_50_min`: total de minutos de HE 50% no mês
- `total_he_50_fmt`: formato HH:MM do total HE 50%
- `total_he_100_min`: total de minutos de HE 100% no mês
- `total_he_100_fmt`: formato HH:MM do total HE 100%

## PROXIMO_ALVO:
Validar se o endpoint `/api/app/funcionario/me/ponto/historico` também precisa expor HE 50% e HE 100% por dia.