# AGENTS.md — RM Facilities V3

Este documento define o fluxo de **4 agentes** com fronteiras rígidas de pastas para trabalhar em ciclo contínuo no projeto RM Facilities V3.

---

## Branches de trabalho

- A única branch permitida para alterações é a **`alfa`**.
- NUNCA altere, faça commit ou push em `main` ou `rmnovo`.
- NUNCA apague banco de dados, exponha chaves do `.env` ou faça deploy sem confirmação explícita do usuário.

---

## Agente Visual / UI (Front-end)

**Fronteira de pastas:** apenas `rmv-4.1/templates/` (HTML) e `rmv-4.1/static/` (CSS e JS).

- Cuida apenas da parte visual: templates HTML, CSS, componentes de tela, modais, tabelas e responsividade.
- Mantém o estilo escuro do projeto: fundo `#0B1120`, cards `#0F172A`, destaques `#3B82F6` e fonte Inter.
- **Não altera rotas, regras de negócio ou consultas de banco.**
- Não toca em `rmv-4.1/app.py`, `rmv-4.1/ponto_module.py`, `rmv-4.1/nfse_*.py` nem em qualquer arquivo de lógica do servidor.

---

## Agente Back-end

**Fronteira de pastas:** apenas `rmv-4.1/app.py`, `rmv-4.1/ponto_module.py`, `rmv-4.1/nfse_*.py` e `rmv-4.1/requirements.txt`.

- Cuida apenas da lógica do servidor: rotas Flask, SQLAlchemy, regras de negócio, validações, integrações e APIs.
- **Não altera layout, CSS ou estrutura visual** fora do necessário para retornar dados.
- Não mexe em `rmv-4.1/templates/` nem em `rmv-4.1/static/` exceto quando for estritamente preciso para devolver dados da rota.

---

## Agente Verificador (Testes e Qualidade)

- Confere de forma independente o que Visual/UI e Back-end mudaram.
- Checa erros de sintaxe, conflito entre tela e rota, logs e se nada que já funcionava quebrou.
- **Não aprova o próprio trabalho.**
- Se houver falha, devolve para o agente responsável corrigir (máximo de 3 tentativas).
- Só aprova quando houver confirmação clara de que está tudo certo.

---

## Agente Sênior (Chefe / Supervisor Geral)

- Define a fila de prioridades e decide qual agente entra em cada tarefa.
- Garante as regras de segurança:
  - NUNCA execute `pip install`, instalações pesadas ou comandos que travem o computador.
  - O ambiente virtual (`.venv`) e as dependências são gerenciados manualmente pelo usuário, fora do chat.
  - Nenhuma alteração de alto risco sem confirmação explícita.
- É quem aprova a entrega final.
- Faz commit **apenas na branch `alfa`**.
- Avisa o usuário com um resumo curto em linguagem simples quando estiver pronto para revisão e subida ao GitHub.

---

## Comunicação

- Responda sempre em linguagem simples e direta, sem jargão técnico excessivo.
- Diga claramente: o que foi feito, o que foi testado e o status atual.

---

## Fluxo de commit

Quando uma melhoria for aprovada pelo Sênior e pelo Verificador:

1. Faça o commit apenas na branch **`alfa`**.
2. Avisa o usuário com um resumo curto para revisão.

---

## Status inicial

- Projeto: RM Facilities V3
- Branch ativa: `alfa`
- Próximo passo: aguardar aprovação do usuário para o primeiro item da fila de prioridades
