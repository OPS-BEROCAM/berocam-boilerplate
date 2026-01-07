from datetime import timedelta
from typing import Annotated, Any
from app.core.security import is_admin  

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.security import OAuth2PasswordRequestForm

from app import crud
from app.api.deps import CurrentUser, SessionDep, get_current_active_superuser,get_empresa_actual
from app.core import security
from app.core.config import settings
from app.core.security import get_password_hash

from app.schemas import Message, NewPassword, Token, UserPublic
from app.utils.utils import (
    generate_password_reset_token,
    generate_reset_password_email,
    send_email,
    verify_password_reset_token,
)
from app.utils.logger import logger

router = APIRouter(tags=["login"])


@router.post("/login/access-token",operation_id="loginAccessToken", response_model=Token)
def login_access_token(
    session: SessionDep,  form_data: Annotated[OAuth2PasswordRequestForm, Depends()],empresa=Depends(get_empresa_actual)
) -> Token:
    """
    OAuth2 compatible token login, get an access token for future requests
    """
    user = crud.authenticate(
        session=session, email=form_data.username, password=form_data.password, empresa_id=empresa.id
    )
    if not user:
        raise HTTPException(status_code=400, detail="Email o contraseña incorrectos")
    elif not user.is_active:
        raise HTTPException(status_code=400, detail="El usuario no está activo")
    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    return Token(
        access_token=security.create_access_token(
            user.id, expires_delta=access_token_expires
        )
    )


@router.post("/login/test-token", response_model=UserPublic, operation_id="loginTestToken")
def test_token(current_user: CurrentUser) -> Any:
    """
    Test access token
    """
    return current_user


@router.post("/password-recovery/{email}",operation_id="loginRecoverPassword")
def recover_password(email: str, session: SessionDep,empresa = Depends(get_empresa_actual)) -> Message:
    """
    Password Recovery
    """
    user = crud.get_user_by_email(session=session, email=email, empresa_id=empresa.id)  # Assuming empresa_id is not required here

    if not user:
        raise HTTPException(
            status_code=404,
            detail="No existe usuario con esa dirección de correo en el sistema.",
        )
    password_reset_token = generate_password_reset_token(email=email)
    email_data = generate_reset_password_email(
        email_to=user.email, email=email, token=password_reset_token,dominio=empresa.dominio if empresa else None
    )
    logger.info("[UTILS]: 📧 Enviando correo electrónico de recuperación de contraseña: %s", email_data)
    send_email(
        email_to=user.email,
        subject=email_data.subject,
        html_content=email_data.html_content,
        db=session,
        empresa_id=empresa.id if empresa else None,
    )
    return Message(message="Envíado correo  electrónico para restablecer la contraseña.")


@router.post("/reset-password/",operation_id="loginResetPassword")
def reset_password(session: SessionDep, body: NewPassword, empresa = Depends(get_empresa_actual)) -> Message:
    """
    Reset password
    """
    email = verify_password_reset_token(token=body.token)
    if not email:
        raise HTTPException(status_code=400, detail="Invalid token")
    user = crud.get_user_by_email(session=session, email=email, empresa_id=empresa.id)  # Assuming empresa_id is not required here
    if not user:
        raise HTTPException(
            status_code=404,
            detail="El usuario no existe en el sistema.",
        )
    elif not user.is_active:
        raise HTTPException(status_code=400, detail="El usuario no está activo")
    hashed_password = get_password_hash(password=body.new_password)
    user.hashed_password = hashed_password
    session.add(user)
    session.commit()
    return Message(message="Se ha actualizado la contraseña correctamente.")


@router.post(
    "/password-recovery-html-content/{email}",
    dependencies=[Depends( get_current_active_superuser)],
    response_class=HTMLResponse,operation_id="loginRecoverPasswordHtmlContent"
)
def recover_password_html_content(email: str, session: SessionDep,empresa =Depends(get_empresa_actual)) -> Any:
    """
    HTML Content for Password Recovery
    """
    user = crud.get_user_by_email(session=session, email=email,emppresa_id=empresa.id)  # Assuming empresa_id is not required here

    if not user:
        raise HTTPException(
            status_code=404,
            detail="El usuario con esa dirección de correo no existe en el sistema.",
        )
    password_reset_token = generate_password_reset_token(email=email)
    email_data = generate_reset_password_email(
        email_to=user.email, email=email, token=password_reset_token
    )

    return HTMLResponse(
        content=email_data.html_content, headers={"subject:": email_data.subject}
    )
