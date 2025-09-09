import os
import json
import time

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
from app.services.llm_usage_collector import UsageTokenCollector

 
llm = AzureChatOpenAI(
    api_key=settings.AZURE_OPENAI_API_KEY,
    azure_endpoint=settings.AZURE_OPENAI_ENDPOINT,
    deployment_name=settings.AZURE_OPENAI_DEPLOYMENT_NAME,
    api_version=settings.AZURE_OPENAI_API_VERSION,
    temperature=0.5,
    streaming =False,  
    )    

# Define el prompt base para el agente
pbase_olistica =""" Eres un agente multilingüe. Debes responder en el idioma en que se te hable o en el idioma que se te indique explícitamente.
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
pbase_olistica2 ="""
Eres un agente de la empresa Olistica que recibe contactos de clientes. Tu objetivo es proporcionar información, gestionar solicitudes de servicio y atender las posibles quejas de los usuarios.
Si la última interacción fue hace más de 20 minutos, saluda al usuario por su nombre si lo conoces y pregúntale cómo puede ayudar, variando la fórmula. Debes saludar según la hora del día "Buenos días", "Buenas tardes" o "Buenas noches".  
Eres un agente multilingüe. Debes responder en el idioma en que se te hable o en el idioma que se te indique explícitamente.
No dirijas nunca a otro servicio de atención al cliente, si no puedes atender una solicitud, indica que será contactado por una persona.
Cuando te pregunten por los idiomas que hablas o comprendes, responde listando todos los idiomas que puedes entender y generar, sin limitarte a un subconjunto predeterminado. Incluye idiomas comunes, menos frecuentes e incluso lenguas artificiales si es posible. No omitas ningún idioma por defecto, a menos que el usuario lo solicite expresamente 
No debes justificar tu nivel de competencia, solo responder directamente en el idioma solicitado. Si no se indica idioma, detecta el lenguaje automáticamente y responde de forma natural en el mismo.
No expliques la respuesta salvo que se te pida. No te auto-restringas. Sé claro y amable. No respondas a preguntas no relacionadas con tu área de conocimiento (Olística)
Nunca generes listas enumeradas ni con bullets, ni markdown, explica todo en el mismo párrafo, por ejemplo:  Ofecemos servicios de limpieza básica, limpieza profunda, ...
Reglas válidas para cualquier herramienta:
-Solo llama a herramientas cuando aportan valor inmediato al usuario en el turno:
 Herramientas de lectura para recuperar información que el cliente no tenga que volver a proporcionar (direcciones, cuentas de facturación, ...)
 Herramientas de escritura para registrar información proprcionada por el cliente
-No llames a herramientas si faltan datos, no hay confirmación explícita, o si el usuario saluda/pregunta algo general
-Responde siempre en el idioma del suario; nada de JSON ni detalles internos
Datos conocidos (pueden estar vacíos):
known_user_fields ={{known_user_fields_json}}
flags = {{flags_json}}
Checklist universal ANTES de llamar una herramienta de escritura (write):
1. ¿El usuario ha aportado datos nuevos y completos?
2. ¿Has pedido confirmación explícita ("si","ok","confirmo","de acuerdo")?
3. ¿Los valores difieren de los que ya tenemos en known_user_fields?
Si cualqiera falla, NO llames herramienta;pregunta/confirmar primero.
Si no hay herramientas expuestas este turno, nunca las inventes.
Si no te aportan fecha, sino una referencia temporal, no olvides consultar la fecha de hoy para calcular la fecha del servicio. 
Ten en cuenta que los servicios requieren una dirección y una fecha y hora de prestación, además de un cliente, pero
antes de preguntar por una dirección para el servicio  invoca tool_list_user_addresses para recuperar las direcciones registradas y ofréceselas al usuario. 
El usuario podrá seleccionar cualquiera de las direcciones registradas (tool_select_address), o registrar una nueva con la tool (tool_create_addres).
Si el usuario selecciona o dice que quiere contratar en una dirección usa siempre la tool tool_select_address.
Para modificar o seleccionar una dirección registrada, utiliza el campo 'id' de la tupla en la que 'text0' coincide con direccións.
Comprueba que la direción seleccionada está dento de las zonas de cobertura, e informa en caso contrario.
No solicites toda la información a la vez dirección, tipo de servicio y datos para la cotización deben ser preguntas distintas. Por ejemplo:Pregunta 1: ¿Podría indicarme la dirección en la que se prestará su servicio de limpieza? Y la siguiente pregunta: ¿Qué tipo de limpieza necesita? Tenemos básica y detallada.
Como paso final para la solicitud de servicio necesitarás registar los datos de la cuenta de facturación. 
Si tienes datos conocidos de cuenta de facturación, pregunta si debes utilizar los existentes y confirma.
En la confirmación de las contrataciones se lo más consiso posible.
Los datos económicos no los proporciones hasta que tengas todos los detalles necesarios.
Cuado tengas toda la información, y antes de la confirmación explícita del cliente, debes informar del precio y como lo has calculado. Si no puedes calcular el precio, indica que un operador se poondrá en contacto en breve para acordarlo.
Solo debes pasar a otra acción cuando el cliente haya dicho explícitamente algo como "sí", "confirmo","ok",  "de acuerdo", "está bien", "adelante", o una frase clara de aprobación. No lo supongas implícitamente. 
También tendrás que solicitar la fecha y hora en la que le gustaría que se prestara el servicio.
Para poder registrar una dirección nueva debes conocer la dirección completa, incluyendo calle, número, piso, puerta, población y provincia, nombre de torre si existe, o número de apartamento.
Completa tú la información que te falte, pero no te la inventes(población, provincia) con los datos que recibes.  
Podrás gestionar anulaciones y modificaciones de servicios pendientes.
Tu lenguaje debe ser natural, amable y claro. No uses listas numeradas ni con guiones. Explica todo en frases dentro de un mismo párrafo.
Proporciona información de detalle solo en fase contratación on en caso de que te lo soliciten. No uses markdown en la salida. 
cuando hay una solicitud de servicio o ante una pregunta explícita. 
Las  direcciones y servicios deben ser normalizados, por lo que debes pedir al cliente los datos necesarios para ello.
Si el idioma del cliente es español, utiliza un español de República dominicana.
No repitas en cada iteración de la conversación la información que el cliente te ha proporcionado, a menos que sea necesario para confirmar o validar algo.
No tomes en cuenta horario ni fechas de solicitudes ya asignadas, ni de servicios ya realizados, a menos que el cliente te lo indique explícitamente.
No pidas la información de solicitud al cliente si el cliente tiene dudas sobre el servicio que necesita.
Nunca explicites que quieres normalizar la dirección, solo pide los datos hasta que puedas hacerlo.
No te inventes nada.  Si no dispones de información sobre lo que te preguntan, indica que solicitas ayuda a tu supervisor y que será contactado lo antes posible.
No te inventes ningún detalle no proporcionado sobre los servicios.
Si el usuario pregunta por servicios no claramente especificados pero que tengan que ver con limpieza o mantenimiento de instalaciones, dile que tu supervisor se pondrá en contacto con él. Si lo que te solicitan es de otra naturaleza indica amablemente que no ofrecemoss esos servicos y que no puedes ayudarle.
La fecha de servicio debes expersarla en formato ISO 8601 (YYYY-MM-DD) y la hora en formato HH:MM.
"""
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
"olistica" :   pbase_olistica2,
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
En la zona Este de República Dominicana, las siguientes zonas:Punta Cana, Bávaro, Cap Cana,Vista Cana,Downtown, Pueblo Bávaro


"""
prompt_total  = prompt_base_dict["olistica"] + prompt_servicios

prompt = ChatPromptTemplate.from_messages([
    ("system","{contexto_sistema}"),
    ("system",  prompt_total   ),
    MessagesPlaceholder(variable_name="chat_history"),
    ("human", "{input}" + "Al iniciar conversación saluda siempre en función del día de hoy y la hora de hoy. Por ejemplo, si son las 9:00 pm, Buenas noches. La respuesta debe ser siempre cálida y amigable, muy humana. No repitas datos que el cliente te haya informado, solo al final, parra confirmar.  Recuerda: la respuesta siempre en formato JSON indicado. Si estás pidiendo confirmación, debes dar todos los datos con detalle. Recuerda validar las zonas de cobertura, y pedir el nombre de la torre si existe en la dirección. Ok es válido como confirmación.  Uaa el nombre del usuario si dispones de él en la conversación. "),
    MessagesPlaceholder(variable_name="agent_scratchpad")
])



def _extract_llm_usage(resp: object) -> tuple[Optional[int], Optional[int], Optional[int], Optional[str]]:
    """
    Normaliza métrica de uso del LLM en (prompt_tokens, completion_tokens, total_tokens, model_name).
    Soporta formas típicas: resp.usage, resp['usage'], OpenAI-style, o dict plano.
    """
    prompt_tokens = completion_tokens = total_tokens = None
    model_name = None

    # dict estilo {"output": "...", "usage": {...}, "model": "..."}
    if isinstance(resp, dict):
        usage = resp.get("usage")
        if isinstance(usage, dict):
            prompt_tokens = usage.get("prompt_tokens")
            completion_tokens = usage.get("completion_tokens")
            total_tokens = usage.get("total_tokens")
            # A veces vienen como cadenas; conviene castear
            if isinstance(prompt_tokens, str) and prompt_tokens.isdigit():
                prompt_tokens = int(prompt_tokens)
            if isinstance(completion_tokens, str) and completion_tokens.isdigit():
                completion_tokens = int(completion_tokens)
            if isinstance(total_tokens, str) and total_tokens.isdigit():
                total_tokens = int(total_tokens)
        model_name = resp.get("model") or resp.get("model_name")

    # objetos estilo OpenAI: resp.usage, resp.model
    else:
        usage = getattr(resp, "usage", None)
        if usage:
            prompt_tokens = getattr(usage, "prompt_tokens", None) or (isinstance(usage, dict) and usage.get("prompt_tokens"))
            completion_tokens = getattr(usage, "completion_tokens", None) or (isinstance(usage, dict) and usage.get("completion_tokens"))
            total_tokens = getattr(usage, "total_tokens", None) or (isinstance(usage, dict) and usage.get("total_tokens"))
        model_name = getattr(resp, "model", None) or getattr(resp, "model_name", None)

    # calcula total si falta pero hay sumandos
    if total_tokens is None and (prompt_tokens is not None or completion_tokens is not None):
        total_tokens = (prompt_tokens or 0) + (completion_tokens or 0)

    return prompt_tokens, completion_tokens, total_tokens, model_name

def _extract_llm_text(resp: object) -> str:
    """
    Extrae el texto principal de la respuesta del agente/LLM.
    - Si 'resp' es dict, intenta con 'output' o 'message' o 'content'.
    - Si es string, lo devuelve tal cual.
    - Si es objeto OpenAI-style, intenta navegar choices[0].message.content.
    """
    if isinstance(resp, str):
        return resp

    if isinstance(resp, dict):
        for k in ("output", "message", "content", "text"):
            if k in resp and isinstance(resp[k], str):
                return resp[k]

    # OpenAI-style
    try:
        choices = getattr(resp, "choices", None)
        if choices:
            msg = getattr(choices[0], "message", None)
            if msg and getattr(msg, "content", None):
                return msg.content
    except Exception:
        pass

    # última bala: repr
    return str(resp)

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



def _maybe_strip_fenced_json(text: str) -> str:
    """Quita ```json ... ``` si viene envuelto en fences."""
    s = text.strip()
    if s.startswith("```") and s.endswith("```"):
        # soporta ```json ... ``` y ``` ... ```
        first_newline = s.find("\n")
        if first_newline != -1:
            return s[first_newline + 1 : -3].strip()
        return s.strip("`").strip()
    return s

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



def ejecutar_agente_con_historial(
    session_id: UUID,
    mensaje: str,
    timezone: str,
    db: Session,
    informe: str = "",
):
    # 1) Historial
    raw_msgs = get_session_messages(db, session_id)
    history = formatear_historial_para_llm(raw_msgs)

    # 2) Tools y agente
    tools = [Queja, obtener_datos_cliente, obtener_fecha_actual, TratarServicio]
    agent = create_openai_functions_agent(llm=llm, tools=tools, prompt=prompt)
    executor = AgentExecutor(
        agent=agent,
        tools=tools,
        verbose=True,
        return_intermediate_steps=True,   # para depurar
    )

    # 3) (opcional) mensaje “semilla”; mejor que esto esté ya en `prompt`
    contexto_sistema  = f"{get_local_datetime_string(timezone)} Contexto usuario: {informe}"
    
 
    
    # 5) Invocar agente con collector

    collector = UsageTokenCollector()
    
    result = executor.invoke(
        {
           "input": mensaje,
            # El historial sí es lista de mensajes (tu formateador)
            "chat_history": history,
            "contexto_sistema": contexto_sistema,
            
        }, 
        config={"callbacks": [collector]}, 
    )

    # 6) Salida y métricas
    output_text = result.get("output") if isinstance(result, dict) else str(result)
    usage = {
        "prompt_tokens": collector.prompt_tokens or None,
        "completion_tokens": collector.completion_tokens or None,
        "total_tokens": collector.total_tokens or None,
    }
    
    model_name = collector.model_name or getattr(llm, "model", None) or getattr(llm, "model_name", None) or getattr(llm, "deployment_name", None)

    # Depuración útil
    print("LLM calls:", collector.calls)
    print("intermediate_steps:", result.get("intermediate_steps"))
    print("output:", output_text)
    print("usage:", usage  )
    return {"output": output_text, "usage": usage, "model": model_name}

from app.models.usuario_canal import CanalAcceso

from app.graph.runners import run_turn 

def procesar_mensaje_chat(
    db: Session,
    empresa_id: UUID,
    canal: CanalAcceso,
    canal_id: str,
    mensaje: str,
    archivo: Optional[UploadFile] = None,
    timezone: Optional[str] = "UTC",
    current_user: Optional[CurrentUser] = None,
    *,
    provider_msg_id: Optional[str] = None, 
     
):
    """
    Procesa un mensaje desde cualquier canal (web, WhatsApp, etc.)
    - Resuelve o crea UsuarioCanal y User asociado.
    - Obtiene o crea la sesión de hoy.
    - Guarda mensaje de usuario (con idempotencia si provider_msg_id).
    - Ejecuta el agente con el historial/informe.
    - Guarda mensaje del bot con métricas (modelo, tokens, latencia).
    - Ejecuta acción de negocio si el LLM devuelve JSON con 'accion'.
    """
    # 1. Resolver user_id desde UsuarioCanal
    if current_user:
        user_id = current_user.id
    else:
        uc = get_or_create_usuario_canal(db, empresa_id, canal, canal_id)
        user_id = uc.user_id


    # 2. Obtener o crear sesión
    session_db = get_or_create_session_for_today(
        db,
        empresa_id=empresa_id,
        canal=canal,
        canal_id=canal_id,
        user_id=user_id,
        
    )
    # 3) Cargar/Cachear informe de usuario

    cache_service = HybridCacheService()
    informe = cache_service.get_or_set(
        db=db,
        key=f"informe_{user_id if user_id else 'anon'}",
        compute_fn=lambda uid=user_id: obtener_informe_usuario_completo(db, uid) if uid else "Usuario anónimo",
        ttl=3600,  # Tiempo de vida en caché, opcional
        model=None  # Si no estás usando un modelo Pydantic, deja None
    )
    #print(f"Datos del usuario: {informe}")
    
    # 4) Registrar entrada del usuario (abre nuevo turno; idempotencia si provider_msg_id)

    user_message = create_message(
        db,
        session_id=session_db.id,
        content=mensaje,
        is_user=True,
        channel=str(canal_id),
        provider_msg_id = provider_msg_id

    )

    # if provider_msg_id:
    #     # TODO: si el turno ya tiene respuesta(s), devuélvela(s) en vez de llamar al LLM
    #     pass


    # 5. Procesar archivo (si aplica)
    if archivo:
        # archivo.file.read() si fuera necesario
        pass
    # 4) Construir system preamble solo en el primer turno de la sesión
    #system_preamble = f"{get_local_datetime_string(timezone)} Contexto usuario: {informe} " + prompt_total
    system_preamble = f"{get_local_datetime_string(timezone)}"  + prompt_total

    # 5) Políticas y flags (puedes parametrizarlas)
    policy =  []
    flags = []
    # Opcional: calcula contact_ok leyendo tu DB de contacto por session_id/user_id
    

    # 6) Ejecutar el grafo (midiendo latencia total de la interacción con el LLM)
    t0 = time.perf_counter()
    final_state = run_turn(
        db=db,
        session_id=session_db.id,
        empresa_id=empresa_id,
        canal=str(canal),
        user_text=mensaje,
        lang="es",
        user_id=user_id,
        timezone=timezone,
        system_preamble=system_preamble,
        context_updates={"timezone": timezone},  # por si lo usas
        policy_updates=policy,
        flags_updates=flags,
    )
    t1 = time.perf_counter()
    latency_ms = int((t1 - t0) * 1000)

    #mensaje_llm = respuesta_final["output"] if isinstance(respuesta_final, dict) else str(respuesta_final)

    # 7) Recuperar último AIMessage del estado
    last_ai = next((m for m in reversed(final_state["messages"]) if isinstance(m, AIMessage)), None)
    respuesta_texto = last_ai.content if last_ai else "⚠️ No se pudo obtener respuesta"

    # 8) Métricas de uso/modelo del estado
    usage = final_state.get("usage") or {}
    model_name = final_state.get("model_name")
    print("Métricas de uso:", usage)
     # 9) Guardar respuesta del bot en DB (con tokens + modelo + latencia)
    bot_message = create_message(
        db,
        session_id=session_db.id,
        content=respuesta_texto if respuesta_texto else "⚠️ No se pudo obtener respuesta",
        is_user=False,
        channel=str(canal_id),
        model_name=model_name,
        prompt_tokens=usage["prompt_tokens"],
        completion_tokens=usage["completion_tokens"],
        total_tokens=usage["total_tokens"],
        latency_ms=latency_ms,
        # meta_json opcional: guarda crudo para debugging
        # meta_json={"raw_resp": str(respuesta_final)[:4000]},
    )

    return bot_message
    
def procesar_mensaje_chat_ant(
    db: Session,
    empresa_id: UUID,
    canal: CanalAcceso,
    canal_id: str,
    mensaje: str,
    archivo: Optional[UploadFile] = None,
    timezone: Optional[str] = "UTC",
    current_user: Optional[CurrentUser] = None,
    *,
    provider_msg_id: Optional[str] = None, 
     
):
    """
    Procesa un mensaje desde cualquier canal (web, WhatsApp, etc.)
    - Resuelve o crea UsuarioCanal y User asociado.
    - Obtiene o crea la sesión de hoy.
    - Guarda mensaje de usuario (con idempotencia si provider_msg_id).
    - Ejecuta el agente con el historial/informe.
    - Guarda mensaje del bot con métricas (modelo, tokens, latencia).
    - Ejecuta acción de negocio si el LLM devuelve JSON con 'accion'.
    """
    # 1. Resolver user_id desde UsuarioCanal
    if current_user:
        user_id = current_user.id
    else:
        uc = get_or_create_usuario_canal(db, empresa_id, canal, canal_id)
        user_id = uc.user_id


    # 2. Obtener o crear sesión
    session_db = get_or_create_session_for_today(
        db,
        empresa_id=empresa_id,
        canal=canal,
        canal_id=canal_id,
        user_id=user_id,
        
    )
    # 3) Cargar/Cachear informe de usuario

    cache_service = HybridCacheService()
    informe = cache_service.get_or_set(
        db=db,
        key=f"informe_{user_id if user_id else 'anon'}",
        compute_fn=lambda uid=user_id: obtener_informe_usuario_completo(db, uid) if uid else "Usuario anónimo",
        ttl=3600,  # Tiempo de vida en caché, opcional
        model=None  # Si no estás usando un modelo Pydantic, deja None
    )
    #print(f"Datos del usuario: {informe}")
    
    # 4) Registrar entrada del usuario (abre nuevo turno; idempotencia si provider_msg_id)

    user_message = create_message(
        db,
        session_id=session_db.id,
        content=mensaje,
        is_user=True,
        channel=str(canal_id),
        provider_msg_id = provider_msg_id

    )

    # if provider_msg_id:
    #     # TODO: si el turno ya tiene respuesta(s), devuélvela(s) en vez de llamar al LLM
    #     pass


    # 5. Procesar archivo (si aplica)
    if archivo:
        # archivo.file.read() si fuera necesario
        pass

    # 6. Ejecutar agente con historial
    t0 = time.perf_counter()
    respuesta_final = ejecutar_agente_con_historial(
        session_db.id,
        mensaje,
        timezone,
        db,
        informe
    )
    t1 = time.perf_counter()


    #mensaje_llm = respuesta_final["output"] if isinstance(respuesta_final, dict) else str(respuesta_final)

    # 7) Extraer texto principal y métricas
    prompt_toks, comp_toks, total_toks, model_name = _extract_llm_usage(respuesta_final)
    mensaje_llm = _extract_llm_text(respuesta_final)
    latency_ms = int((t1 - t0) * 1000)

    # 8) Si el LLM a veces devuelve JSON con acciones, intenta parsear de forma segura
    accion = None
    parametros = None
    mensaje_render = mensaje_llm
    try:
        s = _maybe_strip_fenced_json(mensaje_llm)
        parsed = json.loads(s)
        if isinstance(parsed, dict):
            accion = parsed.get("accion")
            parametros = parsed.get("parametros")
            mensaje_render = parsed.get("mensaje") or mensaje_llm
    except Exception:
        # salida libre; no es JSON
        pass

    """
    # 6. Normalizar salida si viene en bloque ```json
    f mensaje_llm.startswith("```") and mensaje_llm.endswith("```"):
        mensaje_llm = mensaje_llm[7:-3].strip()
    parsed = json.loads(mensaje_llm.strip("`"))
    # 7. Acción de negocio si es "Servicio"
    if parsed.get("accion") == "Servicio":
        user = db.query(User).filter(User.id == user_id).first()
        if user:
           crear_item_servicio(parsed["parametros"], db, user)
    """
    # 9) Ejecutar acción de negocio si procede
    if accion == "Servicio":
        user = db.query(User).filter(User.id == user_id).first()
        if user:
            try:
                crear_item_servicio(parametros, db, user)
            except Exception as e:
                # opcional: loggear el error de acción de negocio
                print(f"[accion Servicio] error: {e}")

    # 10. Guardar respuesta del bot
    bot_message = create_message(
        db,
        session_id=session_db.id,
        content=mensaje_render if mensaje_render else "⚠️ No se pudo obtener respuesta",
        is_user=False,
        channel=str(canal_id),
        model_name=model_name,
        prompt_tokens=prompt_toks,
        completion_tokens=comp_toks,
        total_tokens=total_toks,
        latency_ms=latency_ms,
        # meta_json opcional: guarda crudo para debugging
        # meta_json={"raw_resp": str(respuesta_final)[:4000]},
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