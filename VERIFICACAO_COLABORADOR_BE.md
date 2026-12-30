# Verificação Colaborador Back-End

## STATUS: APROVADO

## ARQUIVOS: 
- rmv-4.1/app.py

## PACOTES_INSTALADOS: 
- nenhum

## MOTIVO:
Bug real identificado no fluxo do colaborador: o endpoint `/api/ponto/coletivo/marcar` (app.py linha 15180) validava férias e afastamento/atestado usando `utcnow().date()` (hoje) antes de calcular `data_ref` (data efetiva considerando turno noturno). Isso permitia a mesma burla dos endpoints do app: colaborador em férias/atestado ontem poderia ter batida registrada hoje referente a ontem.

**Impacto corrigido:** Mesmo bug corrigido nos endpoints `/api/app/funcionario/me/ponto/marcar` e `/marcar-qr` - validação agora usa a data efetiva da batida (`data_ref`) em vez de "hoje".

**Correção aplicada:**
1. Removida validação antecipada que usava `utcnow().date()` 
2. Cálculo de `data_ref = _app_ponto_data_ref_efetiva(funcionario, data_hora) or data_hora.date()` movido para ANTES das validações
3. Validações de férias e afastamento usam `data_ref` em vez de "hoje"
4. Mensagem de erro atualizada para mostrar `data_ref.strftime('%d/%m/%Y')`

## PROXIMO_ALVO:
Verificar se endpoints de ajuste admin (`/api/ponto/ajuste`, `/api/ponto/marcacao/<id>` PUT/DELETE) têm validações semelhantes usando "hoje" indevidamente.