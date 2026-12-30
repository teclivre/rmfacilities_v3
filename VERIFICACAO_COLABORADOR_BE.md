# Verificação Colaborador Back-End

## STATUS: APROVADO

## ARQUIVOS: 
- rmv-4.1/app.py

## PACOTES_INSTALADOS: 
- nenhum

## MOTIVO:
Bug real identificado no fluxo do colaborador: o endpoint `/api/app/funcionario/me/ponto/marcar-qr` (app.py linha 29649) **não suporta modo offline** (parâmetro `data_hora_cliente`), enquanto o endpoint regular `/api/app/funcionario/me/ponto/marcar` (linha 29367) suporta. Isso quebra a funcionalidade offline para leitura de QR Code - se o colaborador bate ponto via QR Code sem internet, não consegue sincronizar depois.

**Impacto corrigido:** Colaboradores que usam QR Code em locais sem internet agora conseguem sincronizar as batidas feitas offline.

**Correção aplicada:** Adicionado suporte ao parâmetro `data_hora_cliente` no endpoint `/marcar-qr`, igual ao endpoint regular `/marcar`:
- Parse do timestamp ISO 8601 enviado pelo app (UTC)
- Conversão para fuso horário APP_TZ (Brasília)
- Validação de janela: máximo 24h no passado, 2min no futuro
- Retorno de erro 400 com mensagem clara se fora da janela ou formato inválido

## PROXIMO_ALVO:
Verificar se há outros endpoints do colaborador com inconsistências similares.