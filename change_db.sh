
source ./venv/bin/activate

cd backend

# Verifica que se haya pasado un mensaje
if [ -z "$1" ]; then
  echo "❌ Error: debes proporcionar un mensaje para la migración."
  echo "Uso: ./migrar.sh \"mensaje de la migración\""
  exit 1
fi

MSG="$1"

# Generar la migración automáticamente
echo "🛠️ Generando nueva migración con mensaje: \"$MSG\"..."
alembic revision --autogenerate -m "$MSG"
STATUS=$?

# Verificar si la generación fue exitosa
if [ $STATUS -eq 0 ]; then
    echo "✅ Migración generada correctamente."

    # Aplicar la migración
    echo "🚀 Aplicando migración..."
    alembic upgrade head

    if [ $? -eq 0 ]; then
        echo "✅ Migración aplicada correctamente."
    else
        echo "❌ Error al aplicar la migración."
        exit 2
    fi
else
    echo "❌ Error al generar la migración."
    exit 1
fi
cd ..