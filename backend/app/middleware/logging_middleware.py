from __future__ import annotations
"""
Middleware de acceso para FastAPI (compacto, 1 línea por petición).

Salida ejemplo:
  2025-10-25 10:05:41 [INFO] app: GET /api/v1/olistica/public/empresa -> 200 (3.1 ms)

Características:
- No imprime cabeceras ni cuerpos.
- Ignora preflights OPTIONS (recomendado).
- En errores (excepciones no manejadas) loguea con exc_info=True.

Si también ves líneas tipo "INFO: 127.0.0.1:8000 - ..." eso es uvicorn.access.
Puedes arrancar con --no-access-log o bajar su nivel desde main.py.
"""

import time
from typing import Callable, Awaitable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from app.utils.logger import logger


class AccessLogMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp):
        super().__init__(app)

    async def dispatch(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        start = time.time()

        # Procesa la petición
        try:
            response: Response = await call_next(request)
        except Exception:
            elapsed_ms = round((time.time() - start) * 1000, 1)
            # En caso de excepción: una línea + stacktrace
            logger.error(
                f"{request.method} {request.url.path} -> 500 (exception) ({elapsed_ms} ms)",
                exc_info=True,
            )
            raise

        # Calcula tiempo
        elapsed_ms = round((time.time() - start) * 1000, 1)

        # Ignora preflight OPTIONS (comenta si quieres verlos)
        if request.method != "OPTIONS":
            # 1 línea compacta, sin pretty ni extra
            logger.info(f"{request.method} {request.url.path} -> {response.status_code} ({elapsed_ms} ms)")

        return response
