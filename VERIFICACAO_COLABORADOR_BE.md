# Verificação Colaborador Back-End

## STATUS: APROVADO

## ARQUIVOS: 
- rmv-4.1/app.py

## PACOTES_INSTALADOS: 
- nenhum

## MOTIVO:
Bug real identificado no fluxo do colaborador: o endpoint admin `/api/funcionarios/ponto/solicitacao-correcao/<id>/decidir` (POST, app.py linha 26527) permitia aprovar correções de ponto **sem validar duplicidade de marcação** no mesmo minuto.

**Casos afetados:**
1. **marcacao_faltando** (criar nova marcação): linha 26600-26650 - criava nova marcação sem verificar se já existe marcação no mesmo minuto
2. **horario_errado** (corrigir horário existente): linha 26563-26594 - altera horário da marcação sem verificar se o novo horário conflita com outra marcação existente

**Impacto corrigido:** RH não consegue mais aprovar correções que criam marcações duplicadas no mesmo minuto, evitando inconsistências no espelho de ponto e cálculos de horas extras incorretos.

**Correção aplicada:** Adicionada validação de duplicidade (mesmo minuto) antes de criar/atualizar marcações no endpoint admin, similar à validação que já existe no endpoint do colaborador (`api_app_ponto_marcar_me`):
- Para "horario_errado": query exclui a própria marcação (`id != marc.id`)
- Para "marcacao_faltando": query simples pois é criação nova
- Ambas usam janela de ±1 minuto ao redor do horário alvo

## PROXIMO_ALVO:
Verificar se o endpoint "marcacao_extra" e "outro" precisam de tratamento específico no endpoint admin.