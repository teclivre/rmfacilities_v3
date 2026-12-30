# LOG_AGENTES_COLABORADOR_BE.md

Projeto: rmfacilities_v3
Branch: alfa
Agente: COLABORADOR BACK-END
Regra de saida: APENAS commit local na branch alfa (PROIBIDO rodar git push).
Verificacao de seguranca: checar `.git/index.lock` antes de editar/commitar; proibido ler/expor `.env`, `*.db`, `*.sqlite` ou `*.tmp`.

## Escopo permitido
- `rmv-4.1/ponto_module.py`
- Modulos e rotas de back-end do aplicativo do colaborador (ponto, batidas, turno noturno, validacoes, API)
- `rmv-4.1/app.py` (apenas se estritamente necessario ao bug do colaborador)
- `rmv-4.1/requirements.txt` (se houver instalacao autorizada no `venv` com `--no-cache-dir`)

## Sinal de parada da fase
- **STATUS_FASE:** `EM_ANDAMENTO` (alterar para `BACKEND_ESTAVEL` quando nao houver mais bug real pendente)

## Modelo de registro (anexar ao final de cada ciclo)
- **DATA:** YYYY-MM-DD HH:MM
- **AGENTE:** COLABORADOR BACK-END
- **HASH_COMMIT:** `<hash curto>` (ou `NENHUM`)
- **ARQUIVOS:** `<lista de arquivos alterados>`
- **RESUMO_ALTERACAO:** `<descricao curta da correcao>`
- **PACOTES_INSTALADOS:** `<nenhum ou lista>`
- **RISCO:** `BAIXO` | `MEDIO` | `ALTO`
- **PENDENTE_PUSH:** `SIM` | `NAO`
- **STATUS_FASE:** `EM_ANDAMENTO` | `BACKEND_ESTAVEL`
- **OBSERVACAO:** `<motivo se nao commitou / LOCK_CONFLICT / proximo alvo>`

---

## Registros

- *(aguardando primeiro ciclo com este log)*
