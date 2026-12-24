web: DATA_DIR=/data DATABASE_URL=sqlite:////data/rmfacilities.db gunicorn --bind 0.0.0.0:${PORT:-5000} --worker-class gevent --workers 2 --worker-connections 500 --timeout 0 --chdir rmv-4.1 app:app
