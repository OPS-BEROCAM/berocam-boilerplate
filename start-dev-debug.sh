#!/bin/bash
cd ./backend/app
mjml email-templates/src/*.mjml -o email-templates/build

cd ../..

#Arranca backend en segundo plano
echo
lsof -ti :8000 | xargs kill -9 2>/dev/null
lsof -ti :5173 | xargs kill -9 2>/dev/null

source venv/bin/activate
cd backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000  --log-config logging-debug.ini&  
BACKEND_PID=$!
cd ..

# Paso 2: Modificar/asegurar USE_REACT_BUILD=true en .env
echo "⚙️  Asegurando USE_REACT_BUILD=true en .env..."

if grep -q "GENERATE_OPEN_API=" .env; then
  sed -i.bak 's/^GENERATE_OPEN_API=.*/GENERATE_OPEN_API=false/' .env
else
  echo "GENERATE_OPEN_API=false" >> .env
fi
if grep -q "USE_REACT_BUILD=" .env; then
  sed -i.bak 's/^USE_REACT_BUILD=.*/USE_REACT_BUILD=false/' .env
else
  echo "USE_REACT_BUILD=false" >> .env
fi
# Arranca frontend en segundo plano
cd frontend
npm run dev &
FRONTEND_PID=$!

# Espera a que ambos terminen (Ctrl+C mata ambos)
wait $BACKEND_PID $FRONTEND_PID
