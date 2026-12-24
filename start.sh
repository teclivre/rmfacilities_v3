#!/bin/bash
# Script de inicialização para plataformas de deploy (Railway, Render, Heroku, etc.)
# A aplicação Flask está em rmv-4.1/app.py

set -e

export DATA_DIR="${DATA_DIR:-/data}"
export DATABASE_URL="${DATABASE_URL:-sqlite:////data/rmfacilities.db}"
export PORT="${PORT:-5000}"
export FLASK_ENV="${FLASK_ENV:-production}"

# Garante que o diretório de dados existe
mkdir -p "$DATA_DIR" "$DATA_DIR/uploads" "$DATA_DIR/wa_backups"

# Aguarda o banco de dados ficar disponível (se usar PostgreSQL)
if [[ "$DATABASE_URL" == postgresql* ]]; then
  echo "Aguardando banco de dados..."
  for i in $(seq 1 30); do
    if python -c "import os; from sqlalchemy import create_engine; create_engine(os.environ['DATABASE_URL']).connect()" 2>/dev/null; then
      echo "Banco de dados disponível."
      break
    fi
    echo "Tentativa $i/30 - banco ainda não respondeu..."
    sleep 2
  done
fi

echo "Iniciando aplicação na porta $PORT..."
exec gunicorn \
  --bind "0.0.0.0:${PORT}" \
  --worker-class gevent \
  --workers 2 \
  --worker-connections 500 \
  --timeout 0 \
  --chdir rmv-4.1 \
  app:app
