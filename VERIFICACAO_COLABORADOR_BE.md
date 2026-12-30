# Verificação Colaborador Back-End

## STATUS: APROVADO

## ARQUIVOS: 
- rmv-4.1/app.py

## PACOTES_INSTALADOS: 
- nenhum

## MOTIVO:
Bug real identificado no fluxo do colaborador: a função `_app_ponto_resumo_dia` (app.py linha 28996) calculava horas trabalhadas, esperadas, saldo, adicional noturno e intrajornada, mas **NÃO calculava horas extras (HE 50% e HE 100%)**. A versão RH equivalente (`_ponto_resumo_func_dia` em ponto_module.py linha 1078) calcula e retorna ambos os campos.

**Impacto corrigido:** Colaboradores agora conseguem ver suas horas extras no app (no resumo do dia, no espelho mensal e no histórico). Apenas o RH via as horas extras antes.

**Correção aplicada:** Adicionado cálculo de HE 50% e HE 100% em `_app_ponto_resumo_dia`, espelhando a lógica de `_ponto_resumo_func_dia` do ponto_module.py:
1. Obter info da escala ativa no dia (tipo e tipo do dia)
2. Verificar se é domingo ou feriado
3. Aplicar regras:
   - Escala 12x36: HE só na folga (50%), dia de trabalho não tem HE
   - Domingo/feriado: HE 100%
   - Demais dias: HE 50%
   - Sem saldo positivo: sem HE
4. Aplicar regra de HE mínima de autorização (60 min)
5. Retornar 8 campos: `he_50_min_bruto`, `he_50_fmt_bruto`, `he_50_min`, `he_50_fmt`, `he_100_min_bruto`, `he_100_fmt_bruto`, `he_100_min`, `he_100_fmt`

**Importante:** O cálculo de HE foi movido para DEPOIS da lógica de tipo de dia (férias, afastamento, feriado, etc.), para usar o `saldo` final ajustado.

## PROXIMO_ALVO:
Validar se o endpoint `/api/app/funcionario/me/ponto/resumo-mes` também precisa agregar totais de HE 50% e HE 100%.