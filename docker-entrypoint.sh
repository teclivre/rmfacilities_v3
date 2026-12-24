#!/bin/bash
# Entrypoint para deploy via Docker (EasyPanel, Railway, etc.)
# Corrige permissoes do volume /data antes de iniciar a aplicacao

set -e

export DATA_DIR="${DATA_DIR:-/data}"
export DATABASE_URL="${DATABASE_URL:-sqlite:////data/rmfacilities.db}"
export PORT="${PORT:-5000}"
export FLASK_ENV="${FLASK_ENV:-production}"

# Garante que o diretório de dados existe
mkdir -p "$DATA_DIR" "$DATA_DIR/uploads" "$DATA_DIR/wa_backups"

# Corrige permissoes do volume /data (montado pelo EasyPanel como root)
# Isso eh necessario porque o volume montado no runtime sobrescreve
# as permissoes definidas no build do Docker
if [ "$(id -u)" = "0" ]; then
    chown -R appuser:appuser /data 2>/dev/null || true
    chmod 777 /data 2>/dev/null || true
    echo "Permissoes de /data corrigidas para appuser"
fi

echo "Iniciando aplicacao na porta $PORT..."

# Executa o gunicorn como appuser para seguranca
if [ "$(id -u)" = "0" ]; then
    exec su -s /bin/bash appuser -c "gunicorn --bind 0.0.0.0:${PORT} --worker-class gevent --workers 2 --worker-connections 500 --timeout 0 app:app"
else
    exec gunicorn --bind "0.0.0.0:${PORT}" --worker-class gevent --workers 2 --worker-connections 500 --timeout 0 app:app
fi
