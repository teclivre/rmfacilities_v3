#!/bin/bash
# Script para fazer commit e push apenas do version.properties
# Ajustado para o caminho correto dentro do projeto

echo "▶ Adicionando version.properties ao git..."
git add mobile-funcionario-android/app/version.properties

echo "▶ Criando commit..."
git commit -m "Auto-update version.properties"

echo "▶ Enviando para o repositório (push)..."
git push

echo "✅ Commit e Push realizados com sucesso!"
