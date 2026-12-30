# Verificação Colaborador Back-End

## STATUS: APROVADO

## ARQUIVOS: 
- rmv-4.1/app.py

## PACOTES_INSTALADOS: 
- nenhum

## MOTIVO:
Bug real identificado no fluxo do colaborador: a função `_app_ponto_min_esperado_jornada_em_data` (app.py linha 28739) calculava minutos esperados apenas via Escala, sem fallback para JornadaTrabalho nem para o campo texto `jornada` do funcionário. Isso diferia da implementação em `ponto_module.py` (`_ponto_min_esperado_data`, linha 406) que possui cadeia completa: Escala → JornadaTrabalho → jornada texto (seg-sex).

**Impacto corrigido:** Colaboradores com `JornadaTrabalho` vinculada mas sem `EscalaFuncionario` recebiam `min_esp = 0`, fazendo **todas as horas trabalhadas aparecerem como hora extra** no app do colaborador e no espelho de ponto.

**Correção aplicada:** Adicionada cadeia de fallback idêntica ao ponto_module.py:
1. Escala rotativa ativa na data (mantido)
2. JornadaTrabalho vinculada — `j.minutos_esperados_weekday(data_obj.weekday())`
3. Campo texto jornada — `_app_ponto_min_esperado_jornada(funcionario)` apenas seg-sex (weekday < 5)

## PROXIMO_ALVO:
Verificar se há outros endpoints que calculam horas esperadas de forma independente (ex: /api/ponto/espelho-mensal, /api/ponto/resumo-dia) para garantir consistência entre app do colaborador e painel RH.