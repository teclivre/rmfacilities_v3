# Verificação Colaborador Back-End

## STATUS: APROVADO

## ARQUIVOS: 
- rmv-4.1/app.py

## PACOTES_INSTALADOS: 
- nenhum

## MOTIVO:
Bug real identificado no fluxo do colaborador: nos endpoints `/api/app/funcionario/me/ponto/marcar` e `/api/app/funcionario/me/ponto/marcar-qr` (app.py linhas 29237 e 29522), as validações de férias e afastamento/atestado usavam `utcnow().date()` (hoje) para verificar se o colaborador pode bater ponto. Porém, o endpoint `/marcar` aceita marcações offline (`data_hora_cliente`) de até 24h no passado, e ambos os endpoints calculam `data_ref` (data efetiva considerando turno noturno) depois das validações. Isso permitia que um colaborador em férias/atestado ontem sincronizasse uma batida referente a ontem hoje, burlando a validação.

**Impacto corrigido:** Agora as validações de férias e afastamento usam `data_ref` (a data efetiva da batida, que considera turno noturno cruzando meia-noite) em vez de "hoje". A mensagem de erro também mostra a data correta.

**Correção aplicada em ambos endpoints:**
1. Removidas validações antecipadas que usavam `utcnow().date()`
2. Validações movidas para DEPOIS do cálculo de `data_ref = _app_ponto_data_ref_efetiva(f, data_hora) or data_hora.date()`
3. Uso de `data_ref` em `_app_funcionario_em_ferias_na_data(f, data_ref)` e `_afastamento_ativo_na_data(f.id, data_ref_str)`
4. Mensagem de erro atualizada para mostrar `data_ref.strftime('%d/%m/%Y')`

## PROXIMO_ALVO:
Validar se há outros endpoints de ponto (ex: `/api/ponto/coletivo/marcar`, ajustes admin) com validações semelhantes usando "hoje" indevidamente.