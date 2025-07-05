#!/bin/bash

# Arranca backend en segundo plano

source venv/bin/activate

lsof -ti :8000 | xargs kill -9 2>/dev/null


if grep -q "GENERATE_OPEN_API=" .env; then
  sed -i.bak 's/^GENERATE_OPEN_API=.*/GENERATE_OPEN_API=true/' .env
else
  echo "GENERATE_OPEN_API=true" >> .env
fi

cd backend


uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 &
BACKEND_PID=$!
# Espera a que el backend esté listo
while ! curl --silent --fail http://localhost:8000/api/v1/openapi.json > /dev/null; do
  echo "Esperando a que el backend esté listo..."
  sleep 1
done
# Borra cliente anterior (opcional)
rm -rf frontend/src/client
 
cd ../frontend
npx openapi-typescript-codegen  --input http://localhost:8000/api/v1/openapi.json  --output  ./src/client --client axios 

cd ..

if grep -q "GENERATE_OPEN_API=" .env; then
  sed -i.bak 's/^GENERATE_OPEN_API=.*/GENERATE_OPEN_API=false/' .env
else
  echo "GENERATE_OPEN_API=false" >> .env
fi



