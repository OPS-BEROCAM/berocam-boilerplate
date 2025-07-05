#!/bin/bash

set -e

# Paso 1: Compilar React
echo "📦 Construyendo React (npm run build)..."
cd frontend
 
if grep -q "^VITE_API_URL=" .env.production; then
  sed -i.bak 's|^VITE_API_URL=.*|VITE_API_URL=http://localhost:8000|' .env.production
else
  echo "VITE_API_URL=http://localhost:8000" >> .env.production
fi
npm install
npm run build
cd ..

# Paso 2: Modificar/asegurar USE_REACT_BUILD=true en .env
echo "⚙️  Asegurando USE_REACT_BUILD=true en .env..."

if grep -q "^USE_REACT_BUILD=" .env; then
  sed -i.bak 's/^USE_REACT_BUILD=.*/USE_REACT_BUILD=true/' .env
else
  echo "USE_REACT_BUILD=true" >> .env
fi

echo "✅ .env actualizado: USE_REACT_BUILD=true"

# Paso 3: Lanzar FastAPI con Uvicorn
echo "🚀 Iniciando FastAPI con Uvicorn..."
# Arranca backend en segundo plano
lsof -ti :8000 | xargs kill -9 2>/dev/null
lsof -ti :5173 | xargs kill -9 2>/dev/null

source venv/bin/activate
cd backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 &
 

echo "✅ Servidor lanzado en segundo plano. Revisa logs/uvicorn.log"
