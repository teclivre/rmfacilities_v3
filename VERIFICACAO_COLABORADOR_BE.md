# Verificação Colaborador Back-End

## STATUS: APROVADO

## ARQUIVOS: 
- rmv-4.1/app.py

## PACOTES_INSTALADOS: 
- nenhum

## MOTIVO:
Bug real identificado no fluxo do colaborador: a função `_app_ponto_min_esperado_jornada` (app.py linha 28718) não tratava formato decimal de jornada (ex: "8,5" ou "8.5" = 8h30min), enquanto a versão admin em `ponto_module.py` (`_ponto_min_esperado_jornada`, linha 189) já tinha esse fix (BUG-FIX 18).

**Impacto corrigido:** Colaboradores com jornada cadastrada como "8,5" (formato decimal brasileiro) tinham horas esperadas calculadas como 8h (480 min) em vez de 8h30min (510 min). Isso fazia parecer que eles tinham 30min de hora extra TODOS OS DIAS no app do colaborador e no espelho de ponto.

**Correção aplicada:** Adicionado parsing de formato decimal (vírgula ou ponto) no `_app_ponto_min_esperado_jornada`, espelhando a lógica do ponto_module.py:
1. Regex `\b(\d{1,2})[,\.](\d)\.?\b` para capturar "8,5" ou "8.5"
2. Calcular `horas * 60 + (frac * 60 // 10)` onde frac é o dígito decimal (5 -> 30min)
3. Também adicionada validação de ranges (horas > 23, minutos > 59) para consistência com ponto_module.py

## PROXIMO_ALVO:
Validar se há outros locais onde a jornada texto é parseada sem o fix decimal (ex: `_app_ponto_min_esperado_jornada_data`).