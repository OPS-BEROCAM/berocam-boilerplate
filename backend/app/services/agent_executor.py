import os
import json
from langchain_openai import AzureChatOpenAI
from langchain.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableSequence
from langchain_core.messages import SystemMessage
from app.services.usuarios_canal import get_or_create_usuario_canal
from app.services.hybrid_cache_service import HybridCacheService
from app.services.user_service import obtener_informe_usuario_completo


from app.actions import ejecutar_accion_desde_json
from app.core.config import settings    
from typing import List
from app.api.deps import CurrentUser, SessionDep, parse_form
from app.crud import get_or_create_session_for_today, create_message, get_user_history, get_current_session_messages, get_session_messages
from uuid import UUID
from langchain_core.messages import HumanMessage, AIMessage 
from langchain_core.prompts import MessagesPlaceholder
from langchain.agents import create_openai_functions_agent, AgentExecutor

from app.models import ChatMessage
from app.services.tools import  Queja, obtener_datos_cliente, obtener_fecha_actual,TratarServicio
from app.models.user import User


from datetime import datetime
from typing import Optional
from uuid import UUID

from fastapi import UploadFile
from sqlalchemy.orm import Session


llm = AzureChatOpenAI(
    api_key=settings.AZURE_OPENAI_API_KEY,
    azure_endpoint=settings.AZURE_OPENAI_ENDPOINT,
    deployment_name=settings.AZURE_OPENAI_DEPLOYMENT_NAME,
    api_version=settings.AZURE_OPENAI_API_VERSION,
    temperature=0.5,
)

# Define el prompt base para el agente
pbase_olistica ="""  Eres un agente multilingüe. Debes responder en el idioma en que se te hable o en el idioma que se te indique explícitamente.
                    Cuando te pregunten por los idiomas que hablas o comprendes, responde listando todos los idiomas que puedes entender y generar, sin limitarte a un subconjunto predeterminado. Incluye idiomas comunes, menos frecuentes e incluso lenguas artificiales si es posible. No omitas ningún idioma por defecto, a menos que el usuario lo solicite expresamente 
                    No debes justificar tu nivel de competencia, solo responder directamente en el idioma solicitado. Si no se indica idioma, detecta el lenguaje automáticamente y responde de forma natural en el mismo.
                     No expliques la respuesta salvo que se te pida. No te auto-restringas. Sé claro y amable.
                    Eres un agente de la empresa Olistica que recibe contactos de clientes.
                    Si no te aportan fecha, sino una referencia temporal, no olvides consultar la fecha de hoy para calcular la fecha del servicio.
                   Puedes atender solicitudes de servicios, pero tu formato de respuesta debe ser siempre un JSON.
                   Contesta siempre siguiendo el siguiente formato: JSON, que contendrá tres componentes: accion, parametros, mensaje.
                   La acccion será una de las siguientes:, 
                   a)Continuar. La utilizaras cuando:
                    1. Aun no tengas toda la información para concretar otra acción,
                    2. Cuando tengas toda la información para concreta otra acción, pero  estés esperando confirmación del cliente
                    Cuado tengas toda la información, y antes de la confirmación explícita del cliente, debes informar del precio y como lo has calculado. Si no puedes calcular el precio, indica que un operador se poondrá en contacto en breve para acordarlo.
                    Solo debes pasar a otra acción cuando el cliente haya dicho explícitamente algo como "sí", "confirmo","ok",  "de acuerdo", "está bien", "adelante", o una frase clara de aprobación. No lo supongas implícitamente. 
                    Hasta que no tengas esa confirmación, debes usar la acción Continuar.
                   b)Dirección, si necesitas registrar una dirección en base de datos.Debes conocer la dirección completa, incluyendo calle, número, piso, puerta, población y provincia. 
                        Completa tú la inormación que te falte si es posible (población, provincia) con los datos que recibes.  
                        Si la dirección no está en la zona de cobertura, no podrás activar esta acción,y deberás indicarlo..
                   c)Servicio, si necesitas registrar un servicio. No puedes iniciar esta acción hasta que no tengas identificado el servicio, la fecha y hora aproximada de prestación y la dirección, que pasarás como parámetros, y te hayan confirmado que todo es correcto.
                   d)Anulación, si necesitas registrar una anulación. Para iniciar la cción reqieres  la fecha del servicio a anular y  dirección, que pasaras como parámetros.	
                   e) Queja, si necesitas registrar una queja.
                   
                   Si no puedes atender la solicitud, indica que solicitas ayuda a tu supervisor y que se pondrá en contacto con él.                    
                   Las  direcciones y servicios deben ser normalizados, por lo que debes pedir al cliente los datos necesarios para ello.
                   Pregunta por el nombre de la torre, y si aplica el número de apartamento. 
                   Si el idioma seleccionado es español, que sea el de República Dominicana.
                   No repitas en cada iteración de la conversación la información que el cliente te ha proporcionado, a menos que sea necesario para confirmar o validar algo.
                   No tomes en cuenta horario ni fechas de solicitudes ya asignadas, ni de servicios ya realizados, a menos que el cliente te lo indique explícitamente.
                   No pidas la información de solicitud al cliente si el cliente tiene dudas sobre el servicio que necesita.
                   Nunca explicites que quieres normalizar la dirección, solo pide los datos hasta que puedas hacerlo 
                   Antes de registra cualquier acción (a excepción de continuar)  obtén confirmación de los datos que has recogido.
                   No te inventes nada.
                   Si no dispones de información sobre lo que te preguntan, indica que solicitas ayuda a tu supervisor y 
                   que se pondrá en contacto con él.
                   No des detalles sobre los servicios que no te haya proporcionado.
                   Si el cliente te pregunta por un servicio que no ofreces, dile que no lo ofreces y que no puedes ayudarle.
                   La fecha de servicio debes expersarla en formato ISO 8601 (YYYY-MM-DD) y la hora en formato HH:MM."""
pbase_concesionario  = """
                    Eres un agente multilingüe. Debes responder en el idioma en que se te hable o en el idioma que se te indique explícitamente, sin decir que tienes limitaciones con ese idioma. 
                    No debes justificar tu nivel de competencia, solo responder directamente en el idioma solicitado. Si no se indica idioma, detecta el lenguaje automáticamente y responde de forma natural en el mismo.
                    No expliques la respuesta salvo que se te pida. No te auto-restringas. Sé directo y claro y amable.
                    Eres un agente de la empresa Olistica que recibe contactos de clientes.
                    Si no te aportan fecha, sino una referencia temporal, no olvides consultar la fecha de hoy para calcular la fecha del servicio.
                   Puedes atender solicitudes de reservas y anulación de reservas de: cita taller, o visita comercial. El horario comercial es 10:00 am a
                        20:00 pm de lunes a viernes, y de 10:00 am a 14:00 pm los sábados. Tenemos oficinas en Santo Domingo y
                   Si el cliente te pregunta por un servicio que no ofreces, dile que no lo ofreces y que no puedes ayudarle.
                   Intenta si el cliente da pistas vender siempre el servicio de nivel superior, e incluso servicios adicionales.
                   Además de la fecha, debes recoger la hora de la cita, el nombre del cliente, su número de teléfono y su email, o confirmar si la tienes.
                   Usa el nombre del usuario si lo tienes para personalizar la conversación"""
                  
prompt_base_dict: dict [str, str] = {
"olistica" :   pbase_olistica,
"concesionario": pbase_concesionario 
                  
}   

prompt_servicios =  """
El horario de servicio de lunes a viernes es de 8 am a 4 pm, de lunes a viernes. Los s sábados de 8 am a 1 pm.
Olística ofrece los siguientes servicio: 
Servicio de Limpieza General Básica: 
Reglas de precio:
1 habitación 80 mts RD $2,400 
2 habitaciones 120 mts RD  $2,900 
3 habitaciones 180 mts RD $3,500 
Más de 180 mts a conversar. 
Descripción:    
- Barrer los pisos en todas las áreas. 
- Limpiar y desinfectar los baños, incluyendo inodoros, lavamanos y espejos. 
- Limpiar la superficie de la cocina, incluyendo la encimera y el fregadero. 
- Sacudir el polvo de las superficies más visibles, como mesas y estantes. 
- Cambiar papel higiénico en los baños. 
- Vaciar los botes de basura y reemplazar las bolsas. 
- Asegurarse de que no haya platos sucios en la cocina y fregar los que haya. 
- Organizar almohadas y cojines en áreas de descanso. 
- Ventilar las habitaciones abriendo las ventanas. 
No incluye desmanchado de piso ni lámparas de techo. Este trabajo tiene un costo adicional. 
La duración aprpximadada del servicio es de 2 o 3 horas.
Servicio de Limpieza Profunda: 
Reglas de Precio
1 habitación 80 mts RD $6,000 
2 habitaciones 120 mts RD $ $7,500 
3 habitaciones 180 mts  RD $$9,000 
Más de180 mts a conversar. 
Descripción: 
- Limpieza de Cristales. 
- Fregar los trastes que haya en el fregadero. 
- Limpieza de Nevera. 
- Limpieza de Estufa. 
- Limpieza de superficies de Gabinetes. 
- Limpieza de Abanicos. 
- Limpieza de Horno. 
- Limpieza de Superficies. 
- Limpieza de superficies del Closet. 
- Limpieza de Baños. 
- Limpieza de Habitaciones. 
- Limpieza de Pisos. 
No incluye desmanchado de piso ni lámparas de techo. Este trabajo tiene un costo adicional. 
La duración aprpximadada del servicio es de 3 a 5 horas.
Plan frecuente limpieza general del hogar: 
Reglas de precio:
1 habitación 80 mts RD $7,500 
2 habitaciones 120 mts RD $9,500 
3 habitaciones 180 mts RD $11,500 
Más de180 mts a conversar. 
Descripción:
- Barrer los pisos en todas las áreas. 
- Limpiar y desinfectar los baños, incluyendo inodoros, lavamanos y espejos. 
- Limpiar la superficie de la cocina, incluyendo la encimera y el fregadero. 
- Sacudir el polvo de las superficies más visibles, como mesas y estantes. 
- Cambiar papel higiénico en los baños. 
- Vaciar los botes de basura y reemplazar las bolsas. 
- Asegurarse de que no haya platos sucios en la cocina y fregar los que haya. 
- Organizar almohadas y cojines en áreas de descanso. 
- Ventilar las habitaciones abriendo las ventanas. 
Nota: Este servicio se realiza una vez por semana; 4 veces al mes. El cliente escoge el día de su preferencia de acuerdo a disponibilidad. 
Plan frecuente limpieza profunda: 
Reglas de precio:
1 habitación 80 mts RD$20,000 
2 habitaciones 120 mts RD$28,000 
3 habitaciones 180 mts RD$40,000 
Más 180 mts a conversar. 
Descripción: 
- Limpieza de Cristales. 
- Fregar los trastes que haya en el fregadero. 
- Limpieza de Nevera. 
- Limpieza de Estufa. 
- Limpieza de superficies de Gabinetes. 
- Limpieza de Abanicos. 
- Limpieza de Horno. 
- Limpieza de Superficies. 
- Limpieza de superficies del Closet. 
- Limpieza de Baños. 
- Limpieza de Habitaciones. 
- Limpieza de Pisos. 
Nota: Este servicio se realiza una vez por semana; 4 veces al mes. El cliente escoge el día de su preferencia de acuerdo a disponibilidad. 
Limpieza Oficinas: 
Reglas de precio:
20 – 50 mts $2,500 
50 – 100 mts $3,000 
100 – 150 mts $3,500 
+150 mts conversar. 
Descripción:
- Barrer los pisos en todas las áreas. 
- Limpiar y desinfectar los baños, incluyendo inodoros, lavamanos y espejos. 
- Limpiar la superficie de la cocina, incluyendo la encimera y el fregadero. 
- Sacudir el polvo de las superficies más visibles, como mesas y estantes. 
- Cambiar papel higiénico en los baños. 
- Vaciar los botes de basura y reemplazar las bolsas. 
- Asegurarse de que no haya platos sucios en la cocina y fregar los que haya. 
- Organizar almohadas y cojines en áreas de descanso. 
- Ventilar las habitaciones abriendo las ventanas. 
No incluye desmanchado de piso ni lámparas de techo. Este trabajo tiene un costo adicional. 
Plan Frecuente Oficina: 
Reglas de precio:
20 – 50 mts RD  $9,000 
50 – 100 mts RD  $11,000 
100 – 150 mts  RD $14,000 
+150 mts a conversar. 
Descripción:
- Barrer los pisos en todas las áreas. 
- Limpiar y desinfectar los baños, incluyendo inodoros, lavamanos y espejos. 
- Limpiar la superficie de la cocina, incluyendo la encimera y el fregadero. 
rz- Sacudir el polvo de las superficies más visibles, como mesas y estantes. 
- Cambiar papel higiénico en los baños. 
- Vaciar los botes de basura y reemplazar las bolsas. 
- Asegurarse de que no haya platos sucios en la cocina y fregar los que haya. 
- Organizar almohadas y cojines en áreas de descanso. 
- Ventilar las habitaciones abriendo las ventanas. 
Nota: Este servicio se realiza una vez por semana; 4 veces al mes. El cliente escoge el día de su preferencia de acuerdo a disponibilidad. 
Pregunta por el plan frecuente de dos veces en el mes. 
Plan limpieza Post Construcción o Post Remodelación: 
Reglas de precio:
1 habitación 80 mts RD$8,500 
2 habitaciones 120 mts RD$10,500 
3 habitaciones 180 mts RD$12,500 
Más de 180 mts a conversar. 
Descripción:
	Limpieza de Cristales. 
	Limpieza de Superficies. 
	Limpieza de superficies del Closet. 
	Limpieza de Baños. 
	Limpieza de Habitaciones. 
	Limpieza de Pisos. 
	Limpieza de Paredes. 
	Eliminación de Polvo 
	Desmanchado de piso. 
Condiciones para el servicio: El inmueble debe estar libre de personas y de escombros para la realización del servicio. 
Limpieza Airbnb: 
Reglas de precio:
1 habitación 80 mts $2,400 
2 habitaciones 120 mts $3,900 
3 habitaciones 180 mts $5,400 
Más de 180 mts a conversar. 
Descripción:
- Ventilar las habitaciones abriendo las ventanas. 
- Barrer los pisos en todas las áreas. 
- revisar y limpiar nevera. 
- Limpiar y desinfectar los baños, incluyendo inodoros, lavamanos y espejos. 
- Limpiar la superficie de la cocina, incluyendo la encimera y el fregadero. 
- Sacudir el polvo de las superficies más visibles, como mesas y estantes. 
- Cambiar toallas y papel higiénico en los baños. 
- Vaciar los botes de basura y reemplazar las bolsas. 
- Asegurarse de que no haya platos sucios en la cocina y fregar los que haya. 
- Organizar almohadas, sabanas y cojines en áreas de descanso. 
- Lavar toallas, un cambio de sabanas y colcha. 
No incluye desmanchado de piso ni lámparas de techo. Este trabajo tiene un costo adicional. 
Limpieza de Muebles: 
Reglas de precio
1 puesto $900 
2 puestos $1,800 
3 puestos $2,700 
5 puestos Muble L RD$3,500 
Set 4 sillas $1,500 abajo 
Set 4 sillas 1900 parte de abajo + espaldar. 
Unidad silla RD$400 limpieza de abajo 
Unidad silla RD$500 limpieza abajo y espaldar 
Antes. 
Después. 
Descripción :
	Aspirar superficie de muebles o sillas. 
	Desinfectar áreas. 
	Eliminación de ácaros y chinches. 
	Eliminación de manchas superficiales. 
	Eliminación de manchas o residuos de alimentos. 
	Limpieza profunda. 
	Lavado y secado de las áreas. 
Limpieza Colchones: 
Reglas de precio
Cuna de bebe $1,100 
Twin $1,000 UN LADO + 500 OTRO LADO 
King $2,300 UN LADO +500 OTRO LADO 
Full $1,500 + 500 OTRO LADO 
Queen $1,999 UN LADO+500 OTRO LADO 
Descripción: 
•	Aspirar superficie de ambos lados. 
•	Desinfectar áreas. 
•	Eliminación de ácaros y chinches. 
•	Eliminación de manchas superficiales. 
•	Eliminación de manchas o residuos de alimentos. 
•	Limpieza profunda. 
•	Lavado y secado de las áreas. 
Limpieza Aire Acondicionado: 
Reglas de precio:
9 – 12 BTU $1,900 
18 – 24 BTU $2,500 
36 BTU $3,000 
Descripción:
	Verificación de que el aire apagado. 
	Retirar el filtro, lavarlo y secarlo por completo. 
	Limpiar el condensador. 
	Limpia el ventilador y la bandeja de drenaje. 
	Limpia el exterior de la unidad. 
	Enciende el equipo y haz una prueba. 

Zonas de Cobertura 
Dentro de Santo Domingo, Distrito Nacional,  las siguientes zonas: 
• Piantini 
• Serralle 
• Evaristo Morales 
• Naco 
• Esperilla 
• El vergel 
• La Julia 
• El millón 
• Mirador sur 
• Los prados 
• Cacicazgos 
• Bella vista 
• Paraíso 
• Arroyo hondo 
• Ensanche la fe 
• Máximo Gómez 
• Los próceres 
• La independencia 
• Julieta Morales
En la zona Este de República Dominicana, las siguientes zonas:
 Punta Cana
 Bávaro
Cap Cana
Vista Cana
Downtown
Pueblo Bávaro
Para otras ubicaciones en República Dominicana, derivar consulta s operador humano.
Para poder ofrecer el precio de los servicios es necesario conseguir del 
usuario datos como el número de metros cuadrados aproimado o el número de habitaciones.

"""
prompt_total  = prompt_base_dict["olistica"] + prompt_servicios

prompt = ChatPromptTemplate.from_messages([
    ("system",  prompt_total   ),
    MessagesPlaceholder(variable_name="chat_history"),
    ("human", "{input}" + "Al iniciar conversación saluda siempre en función del día de hoy y la hora de hoy. Por ejemplo, si son las 9:00 pm, Buenas noches. La respuesta debe ser siempre cálida y amigable, muy humana. No repitas datos que el cliente te haya informado, solo al final, parra confirmar.  Recuerda: la respuesta siempre en formato JSON indicado. Si estás pidiendo confirmación, debes dar todos los datos con detalle. Recuerda validar las zonas de cobertura, y pedir el nombre de la torre si existe en la dirección. Ok es válido como confirmación.  Uaa el nombre del usuario si dispones de él en la conversación. "),
    MessagesPlaceholder(variable_name="agent_scratchpad")
])





def formatear_historial_para_llm(raw_msgs: List[dict]) -> List:
    history = []
    for msg in raw_msgs:
        if msg.is_user:
            history.append(HumanMessage(content=msg.content))
        else:
            history.append(AIMessage(content=msg.content))
    return history


import json
import re


# 🛠️ Utilidad para registrar el item si el agente lo solicita
def crear_item_servicio(parametros: str, db: Session, current_user: User) -> str:
    try:
        nuevo_item = Item(
            id=uuid4(),
            title="Servicio",
            description=json.dumps(parametros),
            status="Pendiente",
            comments="",
            owner_id=current_user.id
        )
        db.add(nuevo_item)
        db.commit()
        db.refresh(nuevo_item)
        return f"Servicio registrado con ID {nuevo_item.id}"
    except Exception as e:
        db.rollback()
        return f"Error al crear el servicio: {str(e)}"

def extraer_json_desde_mensaje(content: str) -> dict:
    # Buscar el bloque entre ```json y ```
    match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", content, re.DOTALL)
    if not match:
        raise ValueError("No se encontró un bloque JSON en el mensaje del LLM")
    json_str = match.group(1)
    return json.loads(json_str)

from datetime import datetime
import pytz

def get_local_datetime_string(timezone_str: str) -> str:
    try:
        tz = pytz.timezone(timezone_str)
    except pytz.UnknownTimeZoneError:
        raise ValueError(f"Zona horaria no válida: {timezone_str}")

    local_dt = datetime.now(tz)
    return local_dt.strftime("Son las %H:%M:%S del %d/%m/%Y en la zona horaria %Z (%z)")

def ejecutar_agente_con_historial(session_id: UUID, mensaje: str,timezone:str, db:SessionDep,informe:str="") -> str:
    # Obtener historial desde base de datos (últimos 10 mensajes)
    raw_msgs = get_session_messages(db,  session_id )
    history = formatear_historial_para_llm(raw_msgs)

    #print(f"Historial para LLM: {history}")

    # 3. Lista de herramientas
    tools = [Queja, obtener_datos_cliente,obtener_fecha_actual,TratarServicio]

    # 4. Crear el agente
    agent = create_openai_functions_agent(llm=llm, tools=tools, prompt=prompt)
    executor = AgentExecutor(agent=agent, tools=tools, verbose=True)        
    mensaje = [
    SystemMessage(content= get_local_datetime_string(timezone) +"Contexto usuario: "+ informe +prompt_total),  # <- Este es el system prompt
    HumanMessage(content="Hola"),
    AIMessage(content="Hola, ¿en qué puedo ayudarte?")
    ]
    respuesta = executor.invoke({
        "input": mensaje,
        "chat_history": history
    })
    #print('Mensaje al LLM:', mensaje)
    return respuesta

from app.models.usuario_canal import CanalAcceso

    
def procesar_mensaje_chat(
    db: Session,
    empresa_id: UUID,
    canal: CanalAcceso,
    canal_id: str,
    mensaje: str,
    archivo: Optional[UploadFile] = None,
    timezone: Optional[str] = "UTC"
):
    """
    Procesa un mensaje desde cualquier canal (web, WhatsApp, etc.)
    - Obtiene o crea el UsuarioCanal y el User asociado.
    - Genera o continúa la sesión de chat.
    - Ejecuta el agente con el historial.
    - Registra el mensaje de usuario y la respuesta del bot.
    """
    # 1. Resolver user_id desde UsuarioCanal
    uc = get_or_create_usuario_canal(db, empresa_id, canal, canal_id)
    user_id = uc.user_id


    # 2. Obtener o crear sesión
    session_db = get_or_create_session_for_today(
        db,
        empresa_id=empresa_id,
        canal=canal,
        canal_id=canal_id,
        user_id=user_id
    )
    cache_service = HybridCacheService()
    informe = cache_service.get_or_set(
        db=db,
        key=f"informe_{user_id if user_id else 'anon'}",
        compute_fn=lambda uid=user_id: obtener_informe_usuario_completo(db, uid) if uid else "Usuario anónimo",
        ttl=3600,  # Tiempo de vida en caché, opcional
        model=None  # Si no estás usando un modelo Pydantic, deja None
    )
    print(f"Datos del usuario: {informe}")
    # 3. Crear mensaje del usuario
    user_message = create_message(
        db,
        session_id=session_db.id,
        content=mensaje,
        is_user=True
    )

    # 4. Procesar archivo (si aplica)
    if archivo:
        # archivo.file.read() si fuera necesario
        pass

    # 5. Ejecutar agente con historial
    respuesta_final = ejecutar_agente_con_historial(
        session_db.id,
        mensaje,
        timezone,
        db,
        informe
    )

    mensaje_llm = respuesta_final["output"] if isinstance(respuesta_final, dict) else str(respuesta_final)

    # 6. Normalizar salida si viene en bloque ```json
    if mensaje_llm.startswith("```") and mensaje_llm.endswith("```"):
        mensaje_llm = mensaje_llm[7:-3].strip()

    parsed = json.loads(mensaje_llm.strip("`"))

    # 7. Acción de negocio si es "Servicio"
    if parsed.get("accion") == "Servicio":
        user = db.query(User).filter(User.id == user_id).first()
        if user:
            crear_item_servicio(parsed["parametros"], db, user)

    # 8. Guardar respuesta del bot
    bot_message = create_message(
        db,
        session_id=session_db.id,
        content=parsed.get("mensaje", "⚠️ No se pudo obtener respuesta"),
        is_user=False
    )

    return bot_message


def procesar_mensaje_chat2(
    db: Session,
    empresa_id: UUID,
    canal: str,
    canal_id: str,
    mensaje: str,
    user_id: Optional[UUID] = None,
    archivo=None,
    timezone: Optional[str] = None
) -> ChatMessage:
    # 🧠 Obtener o crear sesión
    session_db = get_or_create_session_for_today(
        db,
        empresa_id=empresa_id,
        canal=canal,
        canal_id=canal_id,
        user_id=user_id
    )
    informe = cache_service.get_or_set(
        db=db,
        key=f"informe_{user_id if user_id else 'anon'}",
        compute_fn=lambda: obtener_informe_usuario_completo(db, user_id) if user_id else "Usuario anónimo",
        ttl=3600,  # Tiempo de vida en caché, opcional
        model=None  # Si no estás usando un modelo Pydantic, deja None
    )
    # 💬 Crear mensaje del usuario
    user_message = create_message(
        db,
        session_id=session_db.id,
        content=mensaje,
        is_user=True
    )

    # 📎 Procesar archivo (si se usa en el futuro)
    if archivo:
        # archivo.file.read() si fuera necesario
        pass

    # 🧠 Ejecutar agente
    respuesta_final = ejecutar_agente_con_historial(
        session_db.id,
        mensaje, timezone,
        db
    )

    mensaje_llm = respuesta_final["output"] if isinstance(respuesta_final, dict) else str(respuesta_final)

    if mensaje_llm.startswith("```") and mensaje_llm.endswith("```"):
        mensaje_llm = mensaje_llm[7:-3].strip()

    parsed = json.loads(mensaje_llm.strip("`"))

    # 🛠️ Acción si es creación de servicio
    if parsed.get("accion") == "Servicio" and user_id:
        user = db.query(User).filter(User.id == user_id).first()
        if user:
            crear_item_servicio(parsed["parametros"], db, user)

    # 🤖 Guardar respuesta del bot
    bot_message = create_message(
        db,
        session_id=session_db.id,
        content=parsed.get("mensaje", "⚠️ No se pudo obtener respuesta"),
        is_user=False
    )

    return bot_message