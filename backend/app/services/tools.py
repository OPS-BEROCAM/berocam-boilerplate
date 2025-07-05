
from langchain_core.tools import tool
from datetime import datetime
from fastapi import Depends
from uuid import uuid4
from app.api.deps import get_db, get_current_user,reusable_oauth2
from app.models import Item
from app.schemas import ItemCreate, ItemPublic, ItemsPublic, ItemUpdate, Message
from app.core.db import SessionLocal
from app.models import User


def addItem(parametros: str):
    db = SessionLocal()
     
     
@tool
def obtener_datos_cliente(cliente_id: int) -> str:
    """Devuelve información simulada del cliente por su ID."""
    return f"Datos simulados del cliente {cliente_id}: Nombre: Juan Pérez, Estado: Activo"

@tool
def TratarServicio(parametros: str) -> str:
    """Utilizar cuando la acción es Servicio, para registrar la solicitud"""
    addItem(parametros)
    return f'Registro de servicio:{parametros}'

@tool   
def Queja() -> str:
    """Registra una queja del cliente. Usa esta herramienta si el usuario quiere expresar insatisfacción con un servicio, producto o atención recibida."""
    print("Queja recibida")
    return "Hay una queja"


@tool   
def obtener_fecha_actual():
    """Utiliza esta herramienta para obtener la fecha actual en formato dd/mm/yyyy, siempre que el usaruario lo solicigte o sea necesario para el contexto de la conversación."""
    return datetime.now().strftime("%d/%m/%Y")

 
