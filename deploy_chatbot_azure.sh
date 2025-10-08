#!/bin/bash

# CONFIGURACIÓN
RESOURCE_GROUP="berocam-rg2"
LOCATION="westus"
ACR_NAME="berocamregistry"
APP_NAME="chatbot-berocam"
PLAN_NAME="$APP_NAME-plan"
IMAGE_NAME="app_servicios"
TAG="latest"
FULL_IMAGE="$ACR_NAME.azurecr.io/$IMAGE_NAME:$TAG"

set -e

# 1. Crear grupo de recursos si no existe
echo "📁 Verificando grupo de recursos..."
az group show --name $RESOURCE_GROUP &>/dev/null || {
    echo "🚀 Creando grupo de recursos..."
    az group create --name $RESOURCE_GROUP --location $LOCATION
}

# 2. Crear ACR si no existe
echo "🔍 Verificando ACR $ACR_NAME..."
az acr show --name $ACR_NAME --resource-group $RESOURCE_GROUP &>/dev/null || {
    echo "🐳 Creando Azure Container Registry..."
    az acr create --name $ACR_NAME --resource-group $RESOURCE_GROUP --sku Basic --admin-enabled true
}

# 3. Login en el ACR
echo "🔐 Haciendo login en ACR..."
az acr login --name $ACR_NAME

# 4. Build y push imagen
echo "🔨 Construyendo imagen Docker..."
docker build -t $IMAGE_NAME .

echo "🏷️ Etiquetando imagen para ACR..."
docker tag $IMAGE_NAME $FULL_IMAGE

echo "📤 Subiendo imagen a ACR..."
docker push $FULL_IMAGE



echo "✅ ¡Despliegue completado! Tu app está disponible en:"
echo "   🔗 https://$APP_NAME.azurewebsites.net"
