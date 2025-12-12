# graph/tools_pkg/pricing_ast_tools.py
from __future__ import annotations
from apps.utils.logger import logger
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field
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
    PricingRuleCache,
)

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


class CrearCotizacionLineaArgs(BaseModel):
    """
    Línea de cotización (una opción de servicio a valorar).
    """

    opcion_servicio_id: str = Field(
        ...,
        description="ID de la opción de servicio (opt_id) que quieres cotizar.",
    )
    quantity: int = Field(
        1,
        gt=0,
        description="Cantidad/unidades de esta opción.",
    )
    variables: Dict[str, Any] = Field(
        default_factory=dict,
        description=(
            "Valores de las variables de pricing necesarias para esta línea. "
            "Las claves deben coincidir con los nombres devueltos por "
            "get_pricing_params_tool (p.ej.: metros_cuadrados, num_banos, frecuencia, etc.)."
        ),
    )


class CrearCotizacionArgs(BaseModel):
    """
    Argumentos de alto nivel para crear una cotización de servicio.
    El LLM ve este modelo (simplificado) y por debajo lo traducimos al
    CrearCotizacionRequest de la librería de pricing.
    """

    servicio_id: str = Field(
        ...,
        description="ID del servicio (svc_id) para el que se crea la cotización.",
    )
    cliente_id: str = Field(
        ...,
        description="ID de la cuenta/cliente que solicita el servicio.",
    )
    direccion_id: Optional[str] = Field(
        default=None,
        description="ID de la dirección de servicio, si ya está creada.",
    )
    canal: Optional[str] = Field(
        default=None,
        description="Canal por el que entra la solicitud (whatsapp, web, etc.).",
    )
    observaciones: Optional[str] = Field(
        default=None,
        description="Observaciones adicionales del usuario.",
    )
    currency: str = Field(
        "EUR",
        description="Moneda de la cotización (por defecto EUR).",
    )
    lineas: List[CrearCotizacionLineaArgs] = Field(
        ...,
        description=(
            "Listado de líneas de servicio a cotizar. "
            "Normalmente habrá una sola línea para un servicio simple."
        ),
    )
    # Estos dos campos *no* los verá el LLM, pero los puede inyectar tu runtime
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
        self.db: Session = ctx["db"]
        self.logger = ctx.get("logger")
        self.empresa_id: UUID = ctx["empresa_id"]
        self.session_id = ctx.get("session_id")
        self.user_id = ctx.get("user_id")

        # Cache en memoria de reglas de pricing compiladas,
        # compartida entre invocaciones de esta clase.
        self._pricing_cache = PricingRuleCache()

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
        servicio_id: str,
        cliente_id: str,
        direccion_id: Optional[str] = None,
        canal: Optional[str] = None,
        observaciones: Optional[str] = None,
        currency: str = "EUR",
        lineas: List[CrearCotizacionLineaArgs] = None,
        refs: Optional[Dict[str, Any]] = None,
        why: Optional[str] = None,
        **_: Any,
    ) -> Dict[str, Any]:
        """
        Tool de ESCRITURA: evalúa las fórmulas de pricing AST (por opción de servicio)
        y crea una Cotizacion + líneas en BD.

        LangGraph llama con kwargs:
          crear_cotizacion(servicio_id=..., cliente_id=..., lineas=[...], ...)

        Por eso la firma está desglosada en campos simples en lugar de un único objeto.
        """
        
        logger.info(
                "[pricing_ast_tools] crear_cotizacion servicio_id=%s cliente_id=%s why=%s",
                servicio_id,
                cliente_id,
                why,
            )

        if lineas is None:
            lineas = []

        # Adaptar de CrearCotizacionLineaArgs (wrapper) a CrearCotizacionLineaInput (lib)
        lineas_payload: List[CrearCotizacionLineaInput] = []
        for linea in lineas:
            lineas_payload.append(
                CrearCotizacionLineaInput(
                    opcion_servicio_id=linea.opcion_servicio_id,
                    quantity=linea.quantity,
                    variables=linea.variables,
                )
            )

        payload = CrearCotizacionRequest(
            empresa_id=str(self.empresa_id),
            servicio_id=servicio_id,
            currency=currency,
            cliente_id=cliente_id,
            direccion_id=direccion_id,
            canal=canal,
            observaciones=observaciones,
            lineas=lineas_payload,
        )

        resp: CrearCotizacionResponse = _crear_cotizacion(
            payload=payload,
            db=self.db,
            cache=self._pricing_cache,
        )

        return resp.dict()

    # ------------- Exponer como StructuredTool -------------

    def as_tools(self):
        tools = []

        # Tool de lectura: get_pricing_params_tool
        t_params = StructuredTool.from_function(
            name="get_pricing_params_tool",
            description=(
                "Devuelve la especificación de parámetros de pricing para un servicio. "
                "Úsala para saber qué variables debes pedir al usuario (m2, nº baños, etc.) "
                "antes de crear una cotización."
            ),
            func=self.get_pricing_params,
            args_schema=GetPricingParamsArgs,
            tags=["pricing", "read"],
        )
        t_params.metadata = {
            "version": "v1",
            "domain": "pricing",
            "entity": "servicio",
            "write": False,
            "confirmation": "None",
            "allow": [],
            "forbid": [],
            "policies": [],
            "intent_object": "pricing:params",
            "returns": {
                "servicio_id": "ID del servicio.",
                "variables": "Lista de variables definidas para pricing.",
                "param_specs": "Metadata para preguntar/validar variables.",
            },
        }
        tools.append(t_params)

        # Tool de escritura: crear_cotizacion_tool
        t_cot = StructuredTool.from_function(
            name="crear_cotizacion_tool",
            description=(
                "Calcula el precio de uno o varios servicios usando fórmulas de pricing "
                "compiladas (AST) y crea una cotización en la base de datos. "
                "Devuelve subtotal, total, líneas y un mensaje-resumen para el usuario."
            ),
            func=self.crear_cotizacion,
            args_schema=CrearCotizacionArgs,
            tags=["pricing", "write"],
        )
        t_cot.metadata = {
            "version": "v1",
            "domain": "pricing",
            "entity": "cotizacion",
            "write": True,
            "confirmation": "None",  # si queréis, podéis cambiar a 'Before'
            "allow": [],
            "forbid": [],
            "policies": [],
            "intent_object": "cotizacion:servicio",
            "returns": {
                "cotizacion_id": "ID de la cotización creada.",
                "estado": "Estado de la cotización.",
                "subtotal": "Importe subtotal.",
                "total": "Importe total.",
                "lineas": "Resumen de líneas de servicio cotizadas.",
                "mensaje_resumen": "Texto listo para mostrar al usuario con la cotización.",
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
