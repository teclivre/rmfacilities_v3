# Verificação Colaborador Back-End

## STATUS: APROVADO

## ARQUIVOS: 
- rmv-4.1/app.py

## PACOTES_INSTALADOS: 
- nenhum

## MOTIVO:
Bug real identificado no fluxo do colaborador: o endpoint `/api/app/funcionario/me/ponto/espelho/dados` (app.py linha 29880) retornava dados do espelho mensal mas **NÃO expunha os campos de horas extras (HE 50% e HE 100%)**. A função `_app_ponto_resumo_dia` já calculava e retornava `he_50_min`, `he_50_fmt`, `he_100_min`, `he_100_fmt` (e versões `bruto`), mas o endpoint `espelho/dados` constrói manualmente o objeto de cada dia e omitia esses campos.

**Impacto corrigido:** Colaboradores agora conseguem ver as horas extras (HE 50% e HE 100%) no espelho mensal do app (visualização por dia), consistente com o resumo-mes e histórico.

**Correção aplicada:** Adicionados os 8 campos de HE no objeto `dias` do retorno do endpoint `api_app_ponto_espelho_dados_me`:
- `he_50_min_bruto`, `he_50_fmt_bruto`, `he_50_min`, `he_50_fmt`
- `he_100_min_bruto`, `he_100_fmt_bruto`, `he_100_min`, `he_100_fmt`

## PROXIMO_ALVO:
Verificar se o endpoint `/api/app/funcionario/me/ponto/historico` retorna os campos HE (já retorna o objeto resumo completo, deve estar OK).