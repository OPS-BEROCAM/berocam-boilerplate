# CONFIGURACIÓN
RESOURCE_GROUP="GRUPO-SUDAMERICA"
LOCATION="eastus2"
ACR_NAME="berocamregistry2"
APP_NAME="nestor-berocam"
PLAN_NAME="ASP-GRUPOSUDAMERICA-B2"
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
docker build --no-cache -t $IMAGE_NAME .

echo "🏷️ Etiquetando imagen para ACR..."
docker tag $IMAGE_NAME $FULL_IMAGE

echo "📤 Subiendo imagen a ACR..."
docker push $FULL_IMAGE

# 5. 🔄 (NUEVO) Forzar que la Web App refresque la imagen y reinicie
echo "🔁 Forzando pull de la imagen en la Web App y reinicio..."
az webapp config container set \
  -g "$RESOURCE_GROUP" \
  -n "$APP_NAME" \
  --docker-custom-image-name "$FULL_IMAGE" \
  --container-registry-url "https://${ACR_NAME}.azurecr.io" 1>/dev/null

az webapp restart -g "$RESOURCE_GROUP" -n "$APP_NAME" 1>/dev/null

echo "✅ ¡Despliegue completado! Tu app está disponible en:"
echo "   🔗 https://$APP_NAME.azurewebsites.net"
echo "   🐳 Imagen aplicada: $FULL_IMAGE"
