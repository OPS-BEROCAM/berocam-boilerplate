
from fastapi import APIRouter
from app.core.config import settings

from app.api.routes import (items, login, private, users, utils, chat, roles,empresa, empresapublica, media,
                            cuenta, direccion, usuario_canal, servicio, orden_servicio,detalle_orden_servicio,contacto,
                            disponibilidad, recurso, servicio_asignado, zona_geografica, festivos,help_request, opciones_servicio, requisitos_opcion,debug_log,prompt_block,
                            cron,actions, edificios, accesos_qr, accesos, cuota, empresa_function,llm_function, pricing, agent_jobs)

 
api_router = APIRouter()
api_router.include_router(login.router)
api_router.include_router(users.router)
api_router.include_router(utils.router)
api_router.include_router(items.router)
api_router.include_router(chat.router)
api_router.include_router(roles.router)
api_router.include_router(empresa.router)
api_router.include_router(cuenta.router)
api_router.include_router(direccion.router)
api_router.include_router(usuario_canal.router)
api_router.include_router(servicio.router)
api_router.include_router(pricing.router)
api_router.include_router(orden_servicio.router)
api_router.include_router(detalle_orden_servicio.router)
api_router.include_router(empresapublica.router)
api_router.include_router(media.router)   
api_router.include_router(contacto.router)
api_router.include_router(recurso.router)
api_router.include_router(servicio_asignado.router)
api_router.include_router(zona_geografica.router)
api_router.include_router(disponibilidad.router)
api_router.include_router(help_request.router) 
 
api_router.include_router(festivos.router) 
api_router.include_router(opciones_servicio.router)
api_router.include_router(requisitos_opcion.router)

api_router.include_router(cron.router)
api_router.include_router(actions.router)

api_router.include_router(debug_log.router)
api_router.include_router(prompt_block.router)

api_router.include_router(edificios.router)
api_router.include_router(accesos_qr.router)
api_router.include_router(accesos.router)
api_router.include_router(cuota.router)
api_router.include_router(empresa_function.router)
api_router.include_router(llm_function.router)
api_router.include_router(agent_jobs.router)
 
 
if settings.ENVIRONMENT == "local":
    api_router.include_router(private.router)
