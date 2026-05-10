import os
import re
import logging
import sentry_sdk
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.routing import APIRoute
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse, FileResponse
from fastapi.openapi.utils import get_openapi
from fastapi.openapi.docs import get_swagger_ui_html
from starlette.middleware.cors import CORSMiddleware



# ⚙️ Ajusta este import a tu módulo real de settings
from app.core.config import settings
from app.services.langfuse import init_langfuse, shutdown_langfuse

# 🚀 Logger central (inicializa handlers y formato según .env)
from app.utils.logger import logger
from app.middleware.logging_middleware import AccessLogMiddleware

from app.api.main import api_router


def custom_generate_unique_id(route: APIRoute):
    tag = route.tags[0] if route.tags else "default"
    return f"{tag}-{route.name}"


# --- Sentry ---
if settings.SENTRY_DSN and settings.ENVIRONMENT != "local":
    sentry_sdk.init(dsn=str(settings.SENTRY_DSN), enable_tracing=True)

# 🔇 silenciar librerías ruidosas (ajusta a tu gusto)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


# --- App ---
if settings.GENERATE_OPEN_API:
    app = FastAPI(
        title=settings.PROJECT_NAME,
        root_path=None,  # OpenAPI sin prefijo
        generate_unique_id_function=custom_generate_unique_id,
    )
else:
    if settings.ENVIRONMENT == "local":
        app = FastAPI(
            title=settings.PROJECT_NAME,
            generate_unique_id_function=custom_generate_unique_id,
            redoc_url=None,
            docs_url=None,
            open_api_url=None,
        )

        @app.get("/api/v1/{dominio}/openapi.json", include_in_schema=False)
        async def openapi_por_dominio(dominio: str, request: Request):
            schema = get_openapi(
                title=app.title,
                version="1.0.0",
                routes=app.routes,
            )
            # 🔐 Esquema de seguridad Bearer
            schema.setdefault("components", {}).setdefault("securitySchemes", {})["BearerAuth"] = {
                "type": "http",
                "scheme": "bearer",
                "bearerFormat": "JWT",
            }
            schema["security"] = [{"BearerAuth": []}]

            # (opcional) actualizar tokenUrl dinámicamente
            try:
                flows = schema["components"]["securitySchemes"]["OAuth2PasswordBearer"]["flows"]
                flows["password"]["tokenUrl"] = f"/api/v1/{dominio}/login/access-token"
            except KeyError:
                pass

            logger.info("✅ OpenAPI generado para dominio", extra={"dominio": dominio})
            return JSONResponse(
                content=schema,
                headers={
                    "Cache-Control": "no-cache, no-store, must-revalidate",
                    "Pragma": "no-cache",
                    "Expires": "0",
                },
            )

        @app.get("/api/v1/{dominio}/docs", include_in_schema=False)
        async def swagger_ui_por_dominio(dominio: str):
            return get_swagger_ui_html(
                openapi_url=f"/api/v1/{dominio}/openapi.json?nocache={uuid4()}",
                title=f"Documentación API - {dominio}",
            )
    else:
        app = FastAPI(
            title=settings.PROJECT_NAME,
            redoc_url=None,
            docs_url=None,
            open_api_url=None,
            generate_unique_id_function=custom_generate_unique_id,
        )

from app.core.container import bootstrap

@app.on_event("startup")
def startup_seed_workflow():
    bootstrap()
    init_langfuse()
    logger.info("✅ Workflow seed cargado en memoria")


@app.on_event("shutdown")
def shutdown_observability():
    shutdown_langfuse()

# --- CORS ---
if settings.all_cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.all_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

# --- Ruta OpenAPI sin {dominio} cuando GENERATE_OPEN_API=True ---
if settings.GENERATE_OPEN_API:
    @app.get("/api/v1/openapi.json", include_in_schema=False)
    async def custom_openapi_route(_: Request):
        dominio_fijo = "pepe"  # ajusta si necesitas otro dominio fijo

        schema = get_openapi(
            title=app.title,
            version="1.0.0",
            routes=app.routes,
        )

        # Eliminar parámetro de ruta "dominio"
        for path_item in schema["paths"].values():
            for method in path_item.values():
                if "parameters" in method:
                    method["parameters"] = [
                        p for p in method["parameters"]
                        if not (p.get("name") == "dominio" and p.get("in") == "path")
                    ]

        # Eliminar schema residual "Dominio" si existe
        if "components" in schema:
            schemas = schema["components"].get("schemas", {})
            if "Dominio" in schemas:
                del schemas["Dominio"]

        logger.info("🚀 OpenAPI generado con dominio fijo", extra={"dominio_fijo": dominio_fijo})
        return JSONResponse(schema)

# --- API routers ---
if settings.GENERATE_OPEN_API:
    logger.info("🚀 Generando OpenAPI (modo estático)")
    app.include_router(api_router, responses={404: {"description": "Not found"}})
else:
    app.include_router(api_router, prefix="/api/v1/{dominio}", responses={404: {"description": "Not found"}})
    if app.openapi_url is not None:
        logger.info("🚀 OpenAPI habilitado", extra={"openapi_url": app.openapi_url, "prefijo": "/api/v1/{dominio}"})
    else:
        logger.info(
            "🚀 OpenAPI no expuesto",
            extra={"detalle": "Se usa prefijo /api/v1/{dominio} en rutas sin generar esquema OpenAPI"},
        )

# --- Middleware de acceso (logs de request/response) ---
app.add_middleware(AccessLogMiddleware)

# --- Servir frontend React SPA (si procede) ---
if settings.USE_REACT_BUILD:
    API_PREFIX_RE = re.compile(r"^/api(?:/|$)", re.IGNORECASE)

    current_dir = os.path.dirname(os.path.abspath(__file__))
    frontend_path = os.path.abspath(os.path.join(current_dir, "..", "..", "frontend", "dist"))
    assets_path = os.path.join(frontend_path, "assets")

    if not os.path.exists(frontend_path):
        raise RuntimeError(f"❌ No se encontró el directorio frontend/dist en {frontend_path}")

    app.mount("/assets", StaticFiles(directory=assets_path, html=True), name="assets")

    @app.get("/")
    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(_: Request, full_path: str):
        index_file = os.path.join(frontend_path, "index.html")
        logger.info("🚀 Sirviendo SPA", extra={"index": index_file})
        return FileResponse(index_file)
