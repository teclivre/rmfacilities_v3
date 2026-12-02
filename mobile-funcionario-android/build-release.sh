#!/bin/bash
set -e

export ANDROID_HOME="$HOME/Android/Sdk"
export PATH="$ANDROID_HOME/platform-tools:$ANDROID_HOME/tools:$PATH"

PROJ_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$PROJ_DIR"

VERSION_PROPS="$PROJ_DIR/app/version.properties"
CURRENT_CODE=$(grep "VERSION_CODE" "$VERSION_PROPS" | cut -d'=' -f2)
NEW_CODE=$((CURRENT_CODE + 1))

echo "▶ Incrementando versão: $CURRENT_CODE -> $NEW_CODE"
sed -i "s/VERSION_CODE=$CURRENT_CODE/VERSION_CODE=$NEW_CODE/" "$VERSION_PROPS"

echo "▶ Limpando build anterior..."
./gradlew clean

echo "▶ Compilando APK release..."
./gradlew assembleRelease

APK_DIR="$PROJ_DIR/app/build/outputs/apk/release"
APK="$(find "$APK_DIR" -maxdepth 1 -type f -name '*.apk' | sort | tail -n 1)"

if [ -n "$APK" ] && [ -f "$APK" ]; then
    echo ""
    echo "✅ APK gerado com sucesso:"
    echo "   $APK"
    echo ""
    bash "$PROJ_DIR/telegram-upload.sh" "$APK"
    # Se tiver celular conectado via USB, instala automaticamente
    if "$ANDROID_HOME/platform-tools/adb" devices | grep -q "device$"; then
        echo "📱 Celular detectado. Instalando..."
        "$ANDROID_HOME/platform-tools/adb" install -r "$APK"
        echo "✅ Instalado no celular!"
    else
        echo "ℹ️  Nenhum celular conectado via USB. Instale o APK manualmente."
    fi
else
    echo "❌ APK não encontrado. Verifique os erros acima."
    exit 1
fi
