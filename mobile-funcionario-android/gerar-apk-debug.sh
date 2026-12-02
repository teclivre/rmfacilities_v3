#!/usr/bin/env bash
# ============================================================
#  Gera o APK de DEBUG para testes no dispositivo/emulador
#  NÃO usa keystore — instalação direta via adb ou arquivo
#  A cada execução o build.gradle incrementa VERSION_CODE e VERSION_PATCH
#  (mesmo comportamento do build-aab.sh).
#  Uso: ./gerar-apk-debug.sh
# ============================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Gradle needs a full JDK. Prefer a valid JAVA_HOME; otherwise resolve javac
# from PATH so a separate JRE selected by the system cannot break the build.
if [[ -n "${JAVA_HOME:-}" && -x "$JAVA_HOME/bin/java" && -x "$JAVA_HOME/bin/javac" ]]; then
    BUILD_JAVA_HOME="$JAVA_HOME"
else
    JAVAC_BIN="$(command -v javac || true)"
    JAVAC_REAL="$(readlink -f "$JAVAC_BIN" 2>/dev/null || true)"
    if [[ -n "$JAVAC_REAL" ]]; then
        CANDIDATE_JAVA_HOME="$(cd "$(dirname "$JAVAC_REAL")/.." && pwd)"
        if [[ -x "$CANDIDATE_JAVA_HOME/bin/java" && -x "$CANDIDATE_JAVA_HOME/bin/javac" ]]; then
            BUILD_JAVA_HOME="$CANDIDATE_JAVA_HOME"
        fi
    fi
fi

if [[ -z "${BUILD_JAVA_HOME:-}" ]]; then
    echo "❌ JDK completo não encontrado. Instale um JDK ou defina JAVA_HOME apontando para um JDK com java e javac."
    exit 1
fi
export JAVA_HOME="$BUILD_JAVA_HOME"
export PATH="$JAVA_HOME/bin:$PATH"

export ANDROID_HOME="${ANDROID_HOME:-$HOME/Android/Sdk}"

PROPS="app/version.properties"

# --- Lê versão atual (antes do bump) ---
CURRENT_CODE=$(grep "^VERSION_CODE"  "$PROPS" | cut -d= -f2)
MAJOR=$(grep "^VERSION_MAJOR" "$PROPS" | cut -d= -f2)
MINOR=$(grep "^VERSION_MINOR" "$PROPS" | cut -d= -f2)
PATCH=$(grep "^VERSION_PATCH" "$PROPS" | cut -d= -f2)
VERSION_NAME="${MAJOR}.${MINOR}.${PATCH}"

echo ""
echo "============================================"
echo "  RM Facilities — APK DEBUG (para testes)  "
echo "============================================"
echo ""
echo "SDK         : $ANDROID_HOME"
echo "JDK         : $JAVA_HOME"
echo "Dir         : $SCRIPT_DIR"
echo "Versão atual: $VERSION_NAME (code $CURRENT_CODE)"
echo "▶ Após o build será incrementada automaticamente pelo build.gradle"
echo ""

echo "▶ Limpando build anterior..."
./gradlew clean

echo ""
echo "▶ Gerando APK debug..."
./gradlew assembleDebug

# Relê version.properties para pegar a versão real após o bump
REAL_CODE=$(grep "^VERSION_CODE"  "$PROPS" | cut -d= -f2)
REAL_MAJOR=$(grep "^VERSION_MAJOR" "$PROPS" | cut -d= -f2)
REAL_MINOR=$(grep "^VERSION_MINOR" "$PROPS" | cut -d= -f2)
REAL_PATCH=$(grep "^VERSION_PATCH" "$PROPS" | cut -d= -f2)
REAL_VERSION="${REAL_MAJOR}.${REAL_MINOR}.${REAL_PATCH}"

APK_DIR="app/build/outputs/apk/debug"

# Procura primeiro pelo APK com nome versionado gerado pelo build.gradle
APK_FINAL=$(find "$APK_DIR" -name "rmfuncionario-debug-v${REAL_VERSION}-${REAL_CODE}.apk" 2>/dev/null | head -1)

# Fallback: qualquer APK na pasta
if [ -z "$APK_FINAL" ]; then
    APK_FINAL=$(find "$APK_DIR" -name "*.apk" 2>/dev/null | head -1)
fi

echo ""
if [ -n "$APK_FINAL" ] && [ -f "$APK_FINAL" ]; then
    SIZE=$(du -sh "$APK_FINAL" | cut -f1)
    APK_NAME=$(basename "$APK_FINAL")
    echo "============================================"
    echo "  ✅ APK gerado com sucesso!"
    echo "  Arquivo : $SCRIPT_DIR/$APK_FINAL"
    echo "  Tamanho : $SIZE"
    echo "  Versão  : $REAL_VERSION (code $REAL_CODE)"
    echo "============================================"
    echo ""

    TELEGRAM_CONFIG="${TELEGRAM_CONFIG_FILE:-$SCRIPT_DIR/.env.telegram}"
    if [[ -f "$TELEGRAM_CONFIG" ]]; then
        if ! grep -Eq '^[[:space:]]*(export[[:space:]]+)?TELEGRAM_BOT_TOKEN=' "$TELEGRAM_CONFIG" ||
            ! grep -Eq '^[[:space:]]*(export[[:space:]]+)?TELEGRAM_CHAT_ID=' "$TELEGRAM_CONFIG"; then
            echo "❌ Configuração inválida. Use telegram.env.example com TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID."
            exit 1
        fi
        set -a
        # shellcheck disable=SC1090
        source "$TELEGRAM_CONFIG"
        set +a
    fi

    if [[ -z "${TELEGRAM_BOT_TOKEN:-}" || -z "${TELEGRAM_CHAT_ID:-}" ]]; then
        echo "ℹ️  Telegram não configurado; APK não enviado."
        echo "   Copie telegram.env.example para .env.telegram e configure bot token e chat ID."
    else
        echo "▶ Enviando APK ao Telegram..."
        TELEGRAM_RESPONSE="$(
            curl --silent --show-error --fail-with-body \
                --request POST \
                "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendDocument" \
                --form-string "chat_id=${TELEGRAM_CHAT_ID}" \
                --form "document=@${APK_FINAL};filename=${APK_NAME}" \
                --form-string "caption=RM Facilities v${REAL_VERSION} (código ${REAL_CODE})"
        )" || {
            echo "❌ Falha ao enviar o APK para o Telegram. Confira a conexão, bot token e chat ID."
            exit 1
        }
        if ! grep -Eq '"ok"[[:space:]]*:[[:space:]]*true' <<< "$TELEGRAM_RESPONSE"; then
            echo "❌ Telegram recusou o envio do APK."
            exit 1
        fi
        echo "✅ APK enviado ao Telegram."
    fi

    echo "── Opções de instalação ──────────────────────"
    echo "  • Via adb (cabo USB / wireless):"
    echo "    adb install -r \"$SCRIPT_DIR/$APK_FINAL\""
    echo ""
    echo "  • Copiar para o Desktop:"
    echo "    cp \"$SCRIPT_DIR/$APK_FINAL\" ~/Desktop/$APK_NAME"
    echo "──────────────────────────────────────────────"
else
    echo "❌ APK não encontrado. Verifique os erros acima."
    exit 1
fi
