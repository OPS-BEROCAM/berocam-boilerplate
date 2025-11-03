from sqlalchemy.orm import Session
from app.models import User, UsuarioCanal, Cliente, Contacto, DireccionCliente
from typing import Optional

# ----------------------------
# Diccionarios de nombres amigables por modelo
# ----------------------------
NOMBRES_CAMPOS_USER = {
    "id": "ID de usuario",
    "email": "Correo electrónico",
    "nombre": "Nombre",
    "apellido_1": "Primer apellido",
    "apellido_2": "Segundo apellido",
    "telefono_contacto": "Teléfono de contacto",
    "hashed_password": "Contraseña (hash)",
    "is_active": "Activo",
    "role_id": "ID del rol",
    "empresa_id": "ID de la empresa",
}

NOMBRES_CAMPOS_USUARIO_CANAL = {
    "id": "ID de canal",
    "user_id": "ID de usuario",
    "canal": "Tipo de canal",
    "canal_id": "Identificador del canal",
    "empresa_id": "ID de la empresa",
}

NOMBRES_CAMPOS_CLIENTE = {
    "id": "ID del cliente",
    "tipo_documento": "Tipo de documento",
    "numero_documento": "Número de documento",
    "nacionalidad": "Nacionalidad",
    "tipo_cliente": "Tipo de cliente",
    "nombre": "Nombre del cliente",
    "apellido_1": "Primer apellido",
    "apellido_2": "Segundo apellido",
    "sexo": "Sexo",
    "fecha_nacimiento": "Fecha de nacimiento",
    "telefono": "Teléfono",
    "email": "Correo electrónico",
    "fecha_alta": "Fecha de alta",
    "fecha_baja": "Fecha de baja",
    "empresa_id": "ID de la empresa",
}

NOMBRES_CAMPOS_CONTACTO = {
    "id": "ID de contacto",
    "cliente_id": "ID del cliente",
    "user_id": "ID de usuario",
    "rol": "Rol",
    "telefono": "Teléfono",
    "email": "Correo electrónico",
    "principal": "Contacto principal",
}

NOMBRES_CAMPOS_DIRECCION = {
    "id": "ID de dirección",
    "cliente_id": "ID del cliente",
    "empresa_id": "ID de la empresa",
    "etiqueta": "Etiqueta",
    "descripcion": "Descripción",
    "calle": "Calle",
    "numero_calle": "Número",
    "referencia": "Referencia",
    "sector": "Sector",
    "poblacion": "Población",
    "provincia": "Provincia",
    "codigo_postal": "Código Postal",
}

# ----------------------------
# Helpers
# ----------------------------
def _formatear_valor(valor):
    return str(valor) if valor is not None else "No disponible"

def _detalle_modelo_amigable(obj) -> str:
    """Devuelve todos los campos de un modelo con nombres amigables según el tipo de objeto."""
    if not obj:
        return "No hay datos."

    # Determinar el diccionario de nombres amigables según el modelo
    if isinstance(obj, User):
        dicc = NOMBRES_CAMPOS_USER
    elif isinstance(obj, UsuarioCanal):
        dicc = NOMBRES_CAMPOS_USUARIO_CANAL
    elif isinstance(obj, Cliente):
        dicc = NOMBRES_CAMPOS_CLIENTE
    elif isinstance(obj, Contacto):
        dicc = NOMBRES_CAMPOS_CONTACTO
    elif isinstance(obj, DireccionCliente):
        dicc = NOMBRES_CAMPOS_DIRECCION
    else:
        dicc = {}

    partes = []
    for key, value in obj.__dict__.items():
        if not key.startswith("_") and key != "metadata":
            nombre_amigable = dicc.get(key, key)
            partes.append(f"{nombre_amigable}: {_formatear_valor(value)}")
    return "\n".join(partes)

# ----------------------------
# Servicio principal
# ----------------------------
def obtener_informe_usuario_completo(db: Session, user_id: str) -> str:
    """
    Devuelve un informe textual completo de un usuario (User),
    con todos sus campos, canales, clientes y direcciones.
    """
    user: Optional[User] = db.query(User).filter(User.id == user_id).first()
    if not user:
        return f"⚠ No se encontró ningún usuario con id={user_id}."

    informe = ["===== INFORME DEL USUARIO ====="]

    # --------------------------
    # Sección User
    # --------------------------
    informe.append("\n--- Datos del usuario ---")
    informe.append(_detalle_modelo_amigable(user))

    # --------------------------
    # Sección Canales
    # --------------------------
    informe.append("\n--- Canales asociados ---")
    if user.canales:
        for idx, canal in enumerate(user.canales, start=1):
            informe.append(f"\n[Canal {idx}]")
            informe.append(_detalle_modelo_amigable(canal))
    else:
        informe.append("No hay canales registrados.")

    # --------------------------
    # Sección Clientes y Contactos
    # --------------------------
    informe.append("\n--- Clientes asociados ---")
    if user.contactos:
        for idx, contacto in enumerate(user.contactos, start=1):
            informe.append(f"\n[Cliente {idx}]")
            informe.append(">> Datos del contacto:")
            informe.append(_detalle_modelo_amigable(contacto))

            cliente: Cliente = contacto.cliente
            informe.append("\n>> Datos del cliente:")
            informe.append(_detalle_modelo_amigable(cliente))

            if cliente.direcciones:
                for j, direccion in enumerate(cliente.direcciones, start=1):
                    informe.append(f"\n   [Dirección {j}]")
                    informe.append(_detalle_modelo_amigable(direccion))
            else:
                informe.append("\n   No hay direcciones para este cliente.")
    else:
        informe.append("No hay clientes asociados.")

    return "\n".join(informe)
