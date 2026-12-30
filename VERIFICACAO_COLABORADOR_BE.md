# Verificação Colaborador Back-End

## STATUS: APROVADO

## ARQUIVOS: 
- rmv-4.1/app.py

## PACOTES_INSTALADOS: 
- nenhum

## MOTIVO:
Bug real identificado no fluxo do colaborador: a função `_app_ponto_resumo_dia` (app.py linha 28935) calculava horas trabalhadas e saldo, mas **não calculava adicional noturno (`noturno_min`) nem intrajornada (`intrajornada_min`)**. A versão RH equivalente (`_ponto_resumo_func_dia` em ponto_module.py linha 1078) calcula e retorna ambos os campos.

**Impacto corrigido:** Colaboradores em turno noturno (ex: 22:00-06:00) agora veem suas horas noturnas no app (`noturno_min`, `noturno_fmt`), permitindo conferência do adicional noturno. Também veem o intervalo intrajornada gozado (`intrajornada_min`, `intrajornada_fmt`).

**Correção aplicada:** Adicionado cálculo espelhando `ponto_module.py`:
1. Nova helper `_app_calc_intersec_noturno` (idêntica a `_calc_intersec_noturno` do ponto_module.py)
2. Coleta de `intervalos_logicos` durante o loop de marcações
3. Cálculo de `noturno_min` usando período noturno da escala (ou default 22:00-05:00)
4. Cálculo de `intrajornada_min` como soma dos gaps entre intervalos consecutivos
5. Retorno dos 4 novos campos: `noturno_min`, `noturno_fmt`, `intrajornada_min`, `intrajornada_fmt`

## PROXIMO_ALVO:
Validar se o endpoint `/api/app/funcionario/me/ponto/espelho/dados` (espelho mensal do colaborador) também expõe esses novos campos para consistência no PDF e na visualização mensal.