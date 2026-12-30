#!/bin/bash
# Inicia la app de Futbolito Stats en tu PC
cd "$(dirname "$0")"
if [ ! -d venv ]; then
  python3 -m venv venv
  venv/bin/pip install -r requirements.txt
fi
echo "Abre en tu navegador: http://localhost:8000"
venv/bin/python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000