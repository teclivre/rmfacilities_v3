# Verificação Colaborador Back-End

## STATUS: APROVADO

## ARQUIVOS: 
- rmv-4.1/app.py

## PACOTES_INSTALADOS: 
- nenhum

## MOTIVO:
Bug real identificado no fluxo do colaborador: o endpoint `/api/app/funcionario/me/ponto/solicitacao-correcao` (POST, app.py linha 26298) permitia que o colaborador solicitasse correção de ponto para datas que já foram **fechadas** (fechamento diário). Não havia validação impedindo solicitações para dias já fechados pelo gestor.

**Impacto corrigido:** Colaborador não consegue mais abrir solicitações de correção para dias já fechados, evitando trabalho desnecessário para o RH e inconsistências, pois dias fechados não devem ser alterados sem reabertura pelo gestor.

**Correção aplicada:** Adicionada validação no endpoint POST `/api/app/funcionario/me/ponto/solicitacao-correcao` para verificar se o dia já foi fechado (consultar `PontoFechamentoDia`). Se fechado, retorna erro 400 com mensagem clara orientando a contatar o RH.

## PROXIMO_ALVO:
Validar se o endpoint admin `/api/funcionarios/ponto/solicitacao-correcao/<id>/decidir` também deve verificar fechamento (provavelmente sim, mas admin pode ter permissão para forçar).