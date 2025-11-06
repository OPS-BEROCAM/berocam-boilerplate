#!/usr/bin/env bash
set -euo pipefail

# =======================
# CONFIGURACIÓN (ajusta)
# =======================
RESOURCE_GROUP="GRUPO-SUDAMERICA"
LOCATION="eastus2"

ACR_NAME="berocamregistry2"
APP_NAME="nestor-berocam"
PLAN_NAME="ASP-GRUPOSUDAMERICA-B2"

IMAGE_NAME="app_servicios"
TAG="latest"

echo "📁 Verificando grupo de recursos..."
az group show --name "$RESOURCE_GROUP" &>/dev/null || {
  echo "🚀 Creando grupo de recursos..."
  az group create --name "$RESOURCE_GROUP" --location "$LOCATION" 1>/dev/null
}

echo "🔍 Verificando ACR $ACR_NAME..."
az acr show --name "$ACR_NAME" --resource-group "$RESOURCE_GROUP" &>/dev/null || {
  echo "🐳 Creando Azure Container Registry..."
  az acr create \
    --name "$ACR_NAME" \
    --resource-group "$RESOURCE_GROUP" \
    --sku Basic \
    --admin-enabled true 1>/dev/null
}

# Obtén el login server del ACR (algo como: berocamregistry2.azurecr.io)
LOGIN_SERVER="$(az acr show -n "$ACR_NAME" --query loginServer -o tsv)"
FULL_IMAGE="${LOGIN_SERVER}/${IMAGE_NAME}:${TAG}"

echo "🔨 Construyendo y publicando imagen en ACR (con caché de ACR Build)..."
# ACR Build compila en el propio registro y empuja la imagen; aprovecha caché entre builds
az acr build \
  --registry "$ACR_NAME" \
  --image "${IMAGE_NAME}:${TAG}" \
  . 1>/dev/null

# (Opcional) Si prefieres build local + push, descomenta y comenta el bloque ACR Build:
# echo "🔐 Login Docker contra ACR (para build local + push)..."
# az acr login --name "$ACR_NAME"
# echo "🔨 Docker build local..."
# docker build -t "${IMAGE_NAME}:${TAG}" .
# echo "🏷️ Tag + push a ACR..."
# docker tag "${IMAGE_NAME}:${TAG}" "$FULL_IMAGE"
# docker push "$FULL_IMAGE"

# =======================
# IDENTIDAD + ACR PULL
# =======================
echo "🆔 Asignando identidad administrada a la Web App (si no existe ya)..."
APP_PRINCIPAL_ID="$(az webapp identity assign -g "$RESOURCE_GROUP" -n "$APP_NAME" --query principalId -o tsv)"

echo "🎫 Concediendo rol AcrPull a la identidad de la Web App sobre el ACR..."
ACR_ID="$(az acr show -n "$ACR_NAME" --query id -o tsv)"

# El create puede fallar si ya existe; lo reintentamos de forma idempotente
set +e
az role assignment create \
  --assignee-object-id "$APP_PRINCIPAL_ID" \
  --assignee-principal-type ServicePrincipal \
  --role "AcrPull" \
  --scope "$ACR_ID" 1>/dev/null
set -e

# =======================
# CONFIGURAR CONTENEDOR
# =======================
echo "⚙️ Configurando contenedor en la Web App (flag nuevo)..."
az webapp config container set \
  --resource-group "$RESOURCE_GROUP" \
  --name "$APP_NAME" \
  --container-image-name "$FULL_IMAGE" \
  --container-registry-url "https://${LOGIN_SERVER}" 1>/dev/null

# Nota: con identidad administrada + rol AcrPull NO hacen falta user/pass del registro.

echo "🔁 Reiniciando la Web App..."
az webapp restart -g "$RESOURCE_GROUP" -n "$APP_NAME" 1>/dev/null

echo "✅ ¡Despliegue completado!"
echo "   🔗 https://$APP_NAME.azurewebsites.net"
echo "   🐳 Imagen aplicada: $FULL_IMAGE"
