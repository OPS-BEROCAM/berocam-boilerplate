from datetime import datetime
from uuid import UUID
from pydantic import BaseModel
from typing import Optional, List


class ChatRequest(BaseModel):
    message: str

class ChatMessageCreate(BaseModel):
    content: str
    # Indica si el mensaje es del usuario (True) o de la IA/asistente (False). 
    # En entradas del usuario, este valor será True por defecto.
    is_user: bool = True

    # Opcionalmente se podría incluir session_id si se requiere especificar la sesión 
    # destino; en este caso, la lógica de la API puede ignorarlo si siempre se utiliza 
    # la sesión del día actual.
    session_id: Optional[UUID] = None

# 📄 Lectura de mensaje
class ChatMessageRead(BaseModel):
    id: UUID
    session_id: UUID
    content: str
    is_user: bool
    created_at: datetime
    
# 🆕 Creación de sesión (ajustada)
class ChatSessionCreate(BaseModel):
    empresa_id: UUID
    canal: str
    canal_id: str
    canal_confirmado: bool = False
    user_id: Optional[UUID] = None


# 📄 Lectura de sesión
class ChatSessionRead(BaseModel):
    id: UUID
    empresa_id: UUID
    canal: str
    canal_id: str
    canal_confirmado: bool
    user_id: Optional[UUID]
    created_at: datetime
    messages: List[ChatMessageRead] = []
