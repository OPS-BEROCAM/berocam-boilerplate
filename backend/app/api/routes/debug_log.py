from fastapi import APIRouter
from app.utils.logger import logger

router = APIRouter(tags=["debug"], include_in_schema=False)

@router.get("/debug/logs")
def debug_logs():
    logger.info("Ping ok (info)")
    logger.warning("Advertencia de prueba", extra={"warning": True})
    logger.info("Ejecutando tool", extra={"tool": "create_client", "args": {"nombre": "Ana"}})

    try:
        1/0
    except ZeroDivisionError:
        logger.error("Error ejemplo", exc_info=True, extra={"metric": "demo"})

    return {"message": "Logs enviados a consola"}
