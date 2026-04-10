# graph/tools_pkg/pricing_ast_tools.py 
from __future__ import annotations
from app.utils.logger import logger
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy.orm import Session
from langchain_core.tools import StructuredTool

from app.graph.flags import VALID_FLAGS as f  # si no lo usas, lo puedes quitar

from app.pricing_ast_v2.pricing_params_tool import (
    get_pricing_params_tool as _get_pricing_params,
    PricingParamsResponse,
)
from app.pricing_ast_v2.crear_cotizacion_tool import (
    crear_cotizacion_tool as _crear_cotizacion,
    CrearCotizacionRequest,
    CrearCotizacionLineaInput,
    CrearCotizacionResponse,
)
from app.services.cache_service import CacheCentral  
from app.crud.session_state import crud_session_state

# -------------------------------------------------------------------
# SCHEMAS QUE VERÁ EL LLM (wrapper "bonito" para LangGraph)
# -------------------------------------------------------------------


class GetPricingParamsArgs(BaseModel):
    """
    Argumentos que el LLM pasa a la tool de lectura de parámetros de pricing.
    Incluye 'why' porque el runtime lo exige, aunque internamente no se use.
    """

    servicio_id: str = Field(
        ...,
        description=(
            "ID del servicio (svc_id en el catálogo) para el que quieres "
            "los parámetros de pricing."
        ),
    )
    why: Optional[str] = Field(
        default=None,
        description=(
            "Motivo técnico de esta lectura, en formato: "
            "INTENT=consultar | OBJECT=parámetros de pricing | REASON=... | STAGE=<stage>."
        ),
    )
    refs: Optional[Dict[str, Any]] = Field(
        default=None,
        description=(
            "Contexto interno del runtime (user_ctx, address_ctx, etc.). "
            "No se usa para la lógica de esta tool."
        ),
    )


class PublicCrearCotizacionArgs(CrearCotizacionRequest):
    """
    Contrato expuesto al LLM, derivado del modelo interno de la tool.
    - `empresa_id` se inyecta en runtime (se marca excluded para el LLM).
    - Se permite `why`/`refs` para compatibilidad con el grafo.
    """

    model_config = ConfigDict(extra="ignore")

    empresa_id: Optional[str] = Field(
        default=None,
        exclude=True,
        description="Inyectado por el runtime; no lo debe aportar el LLM.",
    )
    why: Optional[str] = Field(
        default=None,
        description="Motivo técnico de la operación (para logs / auditoría interna).",
    )
    refs: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Contexto interno del runtime (user_ctx, address_ctx, etc.).",
    )


# -------------------------------------------------------------------
# CLASE DE TOOLS (INTEGRACIÓN CON EL CONTEXTO DEL GRAFO)
# -------------------------------------------------------------------


class PricingASTTools:
    """
    Wrapper de las tools de pricing AST para que encajen
    en el ecosistema de LangGraph.

    No implementa lógica de pricing; delega todo en app.pricing_ast_v2.
    """

    def __init__(self, ctx: Dict[str, Any]):
        self.ctx = ctx
        self.db: Session = ctx["db"]
        self.logger = ctx.get("logger")
        self.empresa_id: UUID = ctx["empresa_id"]
        self.session_id = ctx.get("session_id")
        self.user_id = ctx.get("user_id")

    @staticmethod
    def _normalize_lang_code(raw: Optional[str]) -> str:
        value = str(raw or "").strip().lower()
        if not value:
            return "es"
        return value.split("-", 1)[0].split("_", 1)[0] or "es"

    def _resolve_language_code(self, refs: Optional[Dict[str, Any]] = None) -> str:
        if isinstance(self.ctx, dict):
            raw_lang = self.ctx.get("lang")
            if isinstance(raw_lang, str) and raw_lang.strip():
                return self._normalize_lang_code(raw_lang)

        if isinstance(refs, dict):
            refs_lang = refs.get("lang")
            if isinstance(refs_lang, str) and refs_lang.strip():
                return self._normalize_lang_code(refs_lang)

        if self.session_id:
            try:
                snap = crud_session_state.get_state(self.db, self.session_id) or {}
                snap_lang = str(snap.get("lang") or "").strip()
                if snap_lang:
                    return self._normalize_lang_code(snap_lang)
            except Exception:
                logger.exception("[pricing_ast_tools] Error resolving language from session_state")

        return "es"

    # ------------- Tool 1: lectura de parámetros de pricing -------------

    def get_pricing_params(
        self,
        servicio_id: str,
        refs: Optional[Dict[str, Any]] = None,
        why: Optional[str] = None,
        **_: Any,
    ) -> Dict[str, Any]:
        """
        Tool de LECTURA: devuelve la definición de variables y especificaciones
        de parámetros de pricing para un servicio concreto.

        """
        if self.logger:
            self.logger.info(
                "[pricing_ast_tools] get_pricing_params servicio_id=%s why=%s",
                servicio_id,
                why,
            )

        resp: PricingParamsResponse = _get_pricing_params(
            empresa_id=str(self.empresa_id),
            servicio_id=servicio_id,
            db=self.db,
        )
        if self.logger:
            self.logger.info(
                "Pricing params servicio %s: %s",
                servicio_id,
                resp.dict()
            )
        # .dict() para que sea serializable como JSON en el estado del grafo
        return resp.dict()

    # ------------- Tool 2: creación de cotización (eval AST + BD) -------------

    def crear_cotizacion(
        self,
        currency: str = "EUR",
        servicios_solicitados: List[CrearCotizacionLineaInput] = None,
        refs: Optional[Dict[str, Any]] = None,
        why: Optional[str] = None,
        **_: Any,
    ) -> Dict[str, Any]:
        """
        Tool de ESCRITURA: evalúa las fórmulas de pricing AST (por opción de servicio)
        y crea una cotización en BD.

        Devuelve una COTIZACIÓN lista para:
          - leer el precio al usuario,
          - persistirla en el estado del grafo (last_quotation),
          - y usarla más tarde al crear la orden.
        """
        logger.info(
            "[pricing_ast_tools] crear_cotizacion why=%s", why,
        )

        if servicios_solicitados is None:
            servicios_solicitados = []

        # Adaptar de CrearCotizacionLineaArgs (wrapper) a CrearCotizacionLineaInput (lib)
        lineas_payload: List[CrearCotizacionLineaInput] = []
        for linea in servicios_solicitados:
            lineas_payload.append(
                CrearCotizacionLineaInput.model_validate(linea)
            )

        payload = CrearCotizacionRequest(
            empresa_id=str(self.empresa_id),
            currency=currency,
            servicios_solicitados=lineas_payload,
            lang=self._resolve_language_code(refs),
        )

        resp: CrearCotizacionResponse = _crear_cotizacion(
            payload=payload,
            db=self.db,
        )

        return resp.dict()

    # ------------- Exponer como StructuredTool -------------


    def as_tools(self):
        tools = []

        # # Tool de lectura: get_pricing_params_tool
        # t_params = StructuredTool.from_function(
        #     name="get_pricing_params_tool",
        #     description=(
        #         "Devuelve la especificación de parámetros de pricing para un servicio. "
        #         "Úsala para saber qué variables debes pedir al usuario (m2, nº baños, etc.) "
        #         "antes de crear una cotización."
        #     ),
        #     func=self.get_pricing_params,
        #     args_schema=GetPricingParamsArgs,
        #     tags=["pricing", "read"],
        # )
        # t_params.metadata = {
        #     "version": "v1",
        #     "domain": "pricing",
        #     "entity": "servicio",
        #     "write": False,
        #     "confirmation": "None",
        #     "allow": [],
        #     "forbid": [],
        #     "policies": [],
        #     "intent_object": "pricing:params",
        #     "returns": {
        #         "servicio_id": "ID del servicio.",
        #         "variables": "Lista de variables definidas para pricing.",
        #         "param_specs": "Metadata para preguntar/validar variables.",
        #     },
        # }
        # tools.append(t_params)

        # Tool de escritura: crear_cotizacion_tool
        t_cot = StructuredTool.from_function(
            name="crear_cotizacion_tool",
            description=(
                "Calcula el precio de uno o varios servicios usando fórmulas de pricing "
                "compiladas (AST) y devuelve una COTIZACIÓN estructurada (no persiste nada). "
                "Cada línea incluye servicio_id/variables/cantidad (la opción se selecciona por applies_when), "
                "junto con currency, total y un mensaje_resumen listo para mostrar al usuario."
            ),
            func=self.crear_cotizacion,
            args_schema=PublicCrearCotizacionArgs,

        )
        t_cot.metadata = {
            "version": "v1",
            "domain": "pricing",
            "entity": "cotizacion",
            "write": True,
            "tags": ["pricing", "write"],
            "confirmation": "Acceptance",
            "allow": [],
            "forbid": [],
            "policies": [],
            "final_flags": ["confirmed_crear_cotizacion"],
            "intent_object": "crear:cotizacion",
            "allowed_procedures": [
                "crear:cotizacion",
                "crear:orden:quotation",
                "actualizar:orden",
                "actualizar:orden:ejecutar",
            ],
            "returns": {
                "empresa_id": "ID de la empresa.",
                "cotizacion": "Objeto de cotización devuelto por la librería (currency, total, servicios_solicitados, mensaje_resumen).",
            },
        }
        tools.append(t_cot)

        return tools


# Punto de entrada para el loader de tools del grafo
def build_tools(ctx: Dict[str, Any]):
    """
    Función estándar que usa tu make_tools(...) para descubrir esta familia de tools.
    """
    return PricingASTTools(ctx).as_tools()
