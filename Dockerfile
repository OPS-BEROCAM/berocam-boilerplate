# =========================================
# Etapa 1: Build del frontend (React)
# =========================================
FROM node:20-alpine AS frontend-builder

WORKDIR /frontend

COPY frontend/package*.json ./
RUN npm install

COPY frontend/ ./

# Limpieza env
RUN rm -f /frontend/.env

# Build
RUN npm run build

RUN echo "✅ BUILD FRONTEND FINALIZADO"


# =========================================
# Etapa 2: Backend (FastAPI)
# =========================================
FROM python:3.12.2-bookworm

WORKDIR /app

# =========================================
# Dependencias sistema
# =========================================
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
      ffmpeg \
      curl \
      ca-certificates \
      gnupg \
      unixodbc-dev \
      gcc \
      g++ \
      build-essential \
      python3-dev \
      protobuf-compiler \
      libprotobuf-dev \
      libgssapi-krb5-2 && \
    rm -rf /var/lib/apt/lists/*


# =========================================
# Microsoft ODBC Driver (SQL Server)
# =========================================
RUN curl -sSL https://packages.microsoft.com/keys/microsoft.asc | gpg --dearmor -o /usr/share/keyrings/microsoft-prod.gpg && \
    echo "deb [arch=amd64 signed-by=/usr/share/keyrings/microsoft-prod.gpg] https://packages.microsoft.com/debian/12/prod bookworm main" > /etc/apt/sources.list.d/microsoft-prod.list && \
    apt-get update && \
    ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18 && \
    rm -rf /var/lib/apt/lists/*


# =========================================
# Python dependencies
# =========================================
COPY requirements.txt .

RUN pip install --upgrade pip setuptools wheel
RUN pip install --no-cache-dir -r requirements.txt


# =========================================
# Código
# =========================================
COPY backend/ backend/
COPY --from=frontend-builder /frontend/dist ./frontend/dist/


# =========================================
# Runtime config
# =========================================
EXPOSE 8000

ENV PYTHONPATH="/app/backend"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]