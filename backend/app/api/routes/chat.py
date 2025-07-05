from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, Form, Path
from typing import List
from sqlalchemy.orm import Session
from uuid import uuid4

from app.services.agent_executor import procesar_mensaje_chat 
from app.api.deps import get_db, get_current_user, get_empresa_actual
from app.crud import (
    get_or_create_session_for_today,
    create_message,
    get_user_history,
    get_current_session_messages
)
from app.schemas import ChatMessageRead, ChatSessionRead, ChatRequest
from app.models import User, Item, Empresa
import json

router = APIRouter(prefix="/chat", tags=["chat"])
# Requiere get_empresa_actual con dominio como parámetro de ruta


@router.post("/send", response_model=ChatMessageRead)
def send_question(
    *,
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
    current_user: User = Depends(get_current_user),  # Siempre autenticado
    message: str = Form(...),
    file: UploadFile = File(None),
    timezone: str = Form(None)
):
    canal = "web"
    canal_id = current_user.email

    return procesar_mensaje_chat(
        db=db,
        empresa_id=empresa.id,
        canal=canal,
        canal_id=canal_id,
        mensaje=message,
        user_id=current_user.id,
        archivo=file,
        timezone=timezone
    )
# 📜 Historial completo de sesiones del usuario
@router.get("/history", response_model=List[ChatSessionRead])
def get_history(
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual),
    current_user: User = Depends(get_current_user),
):
    if not current_user:
        raise HTTPException(status_code=403, detail="Autenticación requerida para ver el historial")
    sessions = get_user_history(db, user_id=current_user.id)
    return [ChatSessionRead.model_validate(s) for s in sessions]


# 📜 Mensajes de la sesión actual de canal
@router.get("/current-session", response_model=List[ChatMessageRead])
def get_current_session_history(
    *,
    db: Session = Depends(get_db),
    empresa = Depends(get_empresa_actual),
    canal: str,
    canal_id: str,
):
    return get_current_session_messages(
        db=db,
        empresa_id=empresa.id,
        canal=canal,
        canal_id=canal_id
    )
