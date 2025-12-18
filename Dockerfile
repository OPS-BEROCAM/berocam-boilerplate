# Etapa 1: Construcción de React
FROM node:20-alpine as frontend-builder

WORKDIR /frontend
COPY frontend/package*.json ./
RUN npm install

COPY frontend/ ./

RUN rm -f /frontend/.env



RUN npm run build

RUN echo "✅ BUILD FRONTEND FINALIZADO"


# Etapa 2: Backend FastAPI
FROM python:3.12-slim-bookworm



WORKDIR /app

# 🔧 Instalar dependencias de sistema necesarias para pyodbc + ODBC Driver


# Instalar dependencias adicionales necesarias (si aún no están incluidas)
# Instalar ODBC Driver de Microsoft y dependencias necesarias
# - ffmpeg: necesario para pydub
# - unixodbc-dev + msodbcsql*: necesario para pyodbc / SQL Server
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
      ffmpeg \
      curl \
      gnupg2 \
      apt-transport-https \
      ca-certificates \
      gnupg \
      unixodbc-dev \
      gcc \
      g++ && \
    curl -sSL https://packages.microsoft.com/keys/microsoft.asc | gpg --dearmor > /etc/apt/trusted.gpg.d/microsoft.gpg && \
    echo "deb [arch=amd64, signed-by=/etc/apt/trusted.gpg.d/microsoft.gpg] https://packages.microsoft.com/debian/12/prod bookworm main" > /etc/apt/sources.list.d/mssql-release.list && \
    apt-get update && \
    ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql17 msodbcsql18 && \
    rm -rf /var/lib/apt/lists/*

# Copia requirements e instala dependencias
# Copiar proyecto completo tal como está en tu máquina
COPY backend/ backend/
COPY --from=frontend-builder /frontend/dist ./frontend/dist/
COPY requirements.txt .
 
RUN pip install --no-cache-dir -r requirements.txt



# Expone el puerto de la API
EXPOSE 8000
ENV PYTHONPATH="/app/backend"
# Comando de arranque de Uvicorn
# Comando de arranque
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--log-config", "/app/backend/logging.ini"]
 
