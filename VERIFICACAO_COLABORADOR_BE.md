# Verificação Colaborador Back-End

## STATUS: APROVADO

## ARQUIVOS: 
- rmv-4.1/app.py

## PACOTES_INSTALADOS: 
- nenhum

## MOTIVO:
Bug real identificado no fluxo do colaborador: o endpoint `/api/app/funcionario/me/ponto/solicitacao-correcao` (POST, app.py linha 26301) permitia que o colaborador solicitasse correção de ponto para datas **futuras**. Não havia validação impedindo data_ref maior que a data atual.

**Impacto corrigido:** Colaborador não consegue mais abrir solicitação de correção para dias que ainda não ocorreram, evitando trabalho desnecessário para o RH e inconsistências no fluxo.

**Correção aplicada:** Adicionada validação no endpoint POST `/api/app/funcionario/me/ponto/solicitacao-correcao` para rejeitar data_ref maior que a data atual (usando localnow().date() para fuso horário correto):
- Parse da data_ref para objeto date
- Comparação com localnow().date() (fuso horário de Brasília)
- Retorna erro 400 com mensagem clara se data_ref > hoje

## PROXIMO_ALVO:
Validar se o endpoint admin `/api/funcionarios/ponto/solicitacao-correcao/<id>/decidir` precisa da mesma validação (provavelmente não, pois admin pode aprovar correções para datas passadas e futuras em casos excepcionais).