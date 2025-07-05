import os
import sentry_sdk
from fastapi import FastAPI
from fastapi.routing import APIRoute,Request
from fastapi.staticfiles import StaticFiles
from starlette.responses import FileResponse
from starlette.middleware.cors import CORSMiddleware
from app.core.config import settings

from app.api.main import api_router
from app.core.config import settings
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse

def custom_generate_unique_id(route: APIRoute):
    tag = route.tags[0] if route.tags else "default"
    return f"{tag}-{route.name}"

if settings.SENTRY_DSN and settings.ENVIRONMENT != "local":
    sentry_sdk.init(dsn=str(settings.SENTRY_DSN), enable_tracing=True)

#pp = FastAPI(
#    title=settings.PROJECT_NAME,
#    openapi_url=f"{settings.API_V1_STR}/openapi.json",
#    generate_unique_id_function=custom_generate_unique_id,
#)

if settings.GENERATE_OPEN_API:
    app = FastAPI(
        title=settings.PROJECT_NAME,
        root_path= None,  # Esto permite que el OpenAPI funcione sin un prefijo de ruta
        generate_unique_id_function=custom_generate_unique_id
    )
else:
    if settings.ENVIRONMENT == "local":
        app = FastAPI(
            title=settings.PROJECT_NAME,
            openapi_url="/openapi.json", 
            generate_unique_id_function=custom_generate_unique_id
        )
    else:
        app = FastAPI(
            title=settings.PROJECT_NAME,
            generate_unique_id_function=custom_generate_unique_id
        )


#CORS
if settings.all_cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.all_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

if settings.GENERATE_OPEN_API:
    @app.get("/api/v1/openapi.json", include_in_schema=False)
    async def custom_openapi_route(request: Request):
        dominio_fijo = "pepe"  # Cambia esto si necesitas otro dominio

        # 1. Generar el esquema original
        openapi_schema = get_openapi(
            title=app.title,
            version="1.0.0",
            routes=app.routes,
        )

        # 3. Eliminar el parámetro de ruta "dominio" en cada método
        for path_item in openapi_schema["paths"].values():
            for method in path_item.values():
                if "parameters" in method:
                    method["parameters"] = [
                        p for p in method["parameters"]
                        if not (p.get("name") == "dominio" and p.get("in") == "path")
                    ]

        # 4. Eliminar el schema residual "Dominio" si existe en components
        if "components" in openapi_schema:
            schemas = openapi_schema["components"].get("schemas", {})
            if "Dominio" in schemas:
                del schemas["Dominio"]
        print("🚀 OpenAPI generado con dominio fijo:", dominio_fijo )
        return JSONResponse(openapi_schema)

# API
if settings.GENERATE_OPEN_API:
    print("🚀Generando OpenAPI")
    app.include_router(api_router,  responses={404: {"description": "Not found"}})
    
else:   
    app.include_router(api_router, prefix="/api/v1/{dominio}", responses={404: {"description": "Not found"}})
    if app.openapi_url is not None:
       print(f"🚀OpenAPI en: {app.openapi_url}, se usará el prefijo"+"/api/v1/{dominio} para las rutas")
    else:
       print("🚀No se expone OpenAPI, se usará el prefijo /api/v1/{dominio} para las rutas y no se generará el esquema OpenAPI")

print(f'🚀Servidor FastAPI iniciado con dominio dinámico: {settings.USE_REACT_BUILD}')
# SERVIR FRONTEND RE CONDICIONALMENTE
if settings.USE_REACT_BUILD:

     
    current_dir = os.path.dirname(os.path.abspath(__file__))
    frontend_path = os.path.abspath(os.path.join(current_dir, "..", "..", "frontend", "dist"))
    assets_path = os.path.join(frontend_path, "assets")

    # Asegúrate de que la ruta existe (y lanza un error más claro si no)
    if not os.path.exists(frontend_path):
        raise RuntimeError(f"❌ No se encontró el directorio frontend/dist en {frontend_path}")
    
    app.mount("/assets", StaticFiles(directory=assets_path, html=True), name="assets")

    @app.get("/")
    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(request: Request, full_path: str):
        index_file = os.path.join(frontend_path, "index.html")
        print(f"🚀 Sirviendo SPA desde: {index_file}")
        return FileResponse(index_file)
    
