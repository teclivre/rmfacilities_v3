#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_FILE="${TELEGRAM_CONFIG_FILE:-$SCRIPT_DIR/.env.telegram}"

if [[ -f "$CONFIG_FILE" ]]; then
    set -a
    # shellcheck disable=SC1090
    source "$CONFIG_FILE"
    set +a
fi

APK_PATH="${1:-}"
VERSION_NAME="${2:-}"
VERSION_CODE="${3:-}"

if [[ -z "$APK_PATH" || ! -f "$APK_PATH" ]]; then
    echo "❌ Informe o caminho de um APK existente para enviar." >&2
    exit 2
fi

if [[ -z "${TELEGRAM_BOT_TOKEN:-}" || -z "${TELEGRAM_CHAT_ID:-}" ]]; then
    echo "ℹ️  Telegram não configurado; APK não enviado."
    echo "   Copie telegram.env.example para .env.telegram e configure bot token e chat ID."
    exit 0
fi

if ! command -v curl >/dev/null 2>&1; then
    echo "❌ curl é necessário para enviar o APK ao Telegram." >&2
    exit 1
fi

APK_NAME="$(basename "$APK_PATH")"
CAPTION="RM Facilities"
if [[ -n "$VERSION_NAME" ]]; then
    CAPTION+=" v${VERSION_NAME}"
fi
if [[ -n "$VERSION_CODE" ]]; then
    CAPTION+=" (código ${VERSION_CODE})"
fi

API_URL="https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendDocument"
if ! RESPONSE="$(
    curl --silent --show-error --fail-with-body \
        --request POST "$API_URL" \
        --form-string "chat_id=${TELEGRAM_CHAT_ID}" \
        --form "document=@${APK_PATH};filename=${APK_NAME}" \
        --form-string "caption=${CAPTION}"
)"; then
    echo "❌ Falha ao enviar o APK para o Telegram. Confira a conexão, bot token e chat ID." >&2
    exit 1
fi

if ! printf '%s' "$RESPONSE" | python3 -c '
import json
import sys
try:
    response = json.load(sys.stdin)
except Exception:
    raise SystemExit(1)
raise SystemExit(0 if response.get("ok") is True else 1)
'; then
    echo "❌ Telegram recusou o envio do APK." >&2
    exit 1
fi

echo "✅ APK enviado ao Telegram: ${APK_NAME}"
