"""Migração: adiciona coluna servicos_json na tabela contrato.

Execução:
    python migrate_contrato_servicos_json.py
"""
import sqlite3
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "instance")
db_path = os.path.join(DATA_DIR, "rmfacilities.db")

# Fallback for different environments if needed
if not os.path.exists(db_path):
    # Try /data if in production-like environment
    if os.path.exists("/data/rmfacilities.db"):
        db_path = "/data/rmfacilities.db"

print(f"Usando banco em: {db_path}")

conn = sqlite3.connect(db_path)
cur = conn.cursor()
try:
    cur.execute(
        "ALTER TABLE contrato ADD COLUMN servicos_json TEXT DEFAULT '[]';"
    )
    print("Coluna 'servicos_json' adicionada com sucesso.")
except sqlite3.OperationalError as e:
    if "duplicate column name" in str(e) or "already exists" in str(e):
        print("Coluna já existe, nada a fazer.")
    else:
        print("Erro:", e)
conn.commit()
conn.close()
