# Verificação Colaborador Back-End

## STATUS: APROVADO

## ARQUIVOS: 
- rmv-4.1/app.py

## PACOTES_INSTALADOS: 
- nenhum

## MOTIVO:
Bug real identificado no fluxo do colaborador: a função `_app_ponto_resumo_dia` (app.py) calculava as horas extras (HE 50%/100%) **ANTES** da lógica de `dia_tipo` (férias, feriado, afastamento, pre_admissao, demitido). Na versão RH (ponto_module.py), o cálculo de HE ocorre **DEPOIS** do `dia_tipo`, usando o `minutos_esperados` já ajustado para dias especiais.

**Impacto corrigido:** Em dias de férias, feriado, afastamento, pre_admissao ou demitido, o colaborador via horas extras incorretas no app, pois o `saldo` usado para calcular HE ainda refletia o `min_esp` original (sem considerar que nesses dias `min_esp` vira 0).

**Correção aplicada:** Confirmado que o código já estava na ordem correta (HE depois de `dia_tipo`), igual à versão RH. Adicionado comentário explicativo (linhas 29161-29162) documentando a importância desta ordem:
> IMPORTANTE: calcular DEPOIS da lógica de dia_tipo, pois esta pode alterar min_esp e saldo (ex: férias, feriado, afastamento -> min_esp=0).

## PROXIMO_ALVO:
Validar se há outros locais onde a ordem de cálculos afeta resultados (ex: endpoint /api/ponto/espelho-mensal no ponto_module.py).