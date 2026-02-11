from __future__ import annotations

from typing import List, Optional
from uuid import UUID
from decimal import Decimal

from langchain_core.tools import StructuredTool

from app.models.cuota import EstadoCuota
from app.models.empresa import Empresa
from app.models.user import User
from app.models.direccion import Direccion
from app.models.cuenta import Cuenta
from app.crud.cuota import crud_cuota
from app.graph.tools_schemas.cuotas import (
    ListarCuotasArgs,
    ListarCuotasResult,
    CuotaItem,
    CuotaLineaOut,
)


def _fmt(val) -> Optional[str]:
    if val is None:
        return None
    return str(val).strip() or None


def _direccion_label(d: Optional[Direccion]) -> str:
    if not d:
        return "(sin dirección)"
    parts = []
    etiqueta = _fmt(getattr(d, "etiqueta", None))
    calle = _fmt(getattr(d, "calle", None))
    numero = _fmt(getattr(d, "numero_calle", None))
    referencia = _fmt(getattr(d, "referencia", None))
    sector = _fmt(getattr(d, "sector", None))
    poblacion = _fmt(getattr(d, "poblacion", None))
    provincia = _fmt(getattr(d, "provincia", None))
    if calle:
        via = calle
        if numero:
            via += f", {numero}"
        parts.append(via)
    if referencia:
        parts.append(f"({referencia})")
    loc = ", ".join(p for p in [sector, poblacion, provincia] if p)
    if loc:
        parts.append(loc)
    label = " - ".join(parts) if parts else str(d.id)
    return f"{etiqueta}: {label}" if etiqueta else label


class CuotasToolFactory:
    """
    Tool para CONSULTAR cuotas de comunidad.
    """

    def __init__(self, ctx):
        self.ctx = ctx

    def _get_ctx(self, key: str):
        if isinstance(self.ctx, dict):
            return self.ctx.get(key)
        return getattr(self.ctx, key)

    def _listar_cuotas_impl(self, **raw_kwargs) -> ListarCuotasResult:
        args = ListarCuotasArgs(**raw_kwargs)

        db = self._get_ctx("db")
        try:
            empresa: Empresa = self._get_ctx("empresa")
            empresa_id = empresa.id
        except Exception:
            empresa_id = self._get_ctx("empresa_id")
            if not empresa_id:
                raise ValueError("No se pudo determinar la empresa en el contexto.")

        estado_enum: Optional[EstadoCuota] = None
        if args.estado_pago:
            try:
                estado_enum = EstadoCuota(args.estado_pago)
            except Exception:
                raise ValueError(
                    f"estado_pago inválido: {args.estado_pago}. Valores válidos: "
                    "pendiente, pagada, impagada, anulada."
                )

        direccion_id = UUID(str(args.direccion_id)) if args.direccion_id else None
        cuenta_id = UUID(str(args.cuenta_id)) if args.cuenta_id else None

        cuotas = crud_cuota.search(
            db,
            empresa_id=empresa_id,
            direccion_id=direccion_id,
            cuenta_id=cuenta_id,
            anio=args.anio,
            mes=args.mes,
            estado_pago=estado_enum,
            q=args.q,
            limit=args.limit,
            offset=args.offset,
        )

        items: List[CuotaItem] = []
        for c in cuotas:
            dir_label = _direccion_label(getattr(c, "direccion", None))
            cuenta: Optional[Cuenta] = getattr(c, "cuenta", None)
            propietario = " ".join(
                p for p in [
                    _fmt(getattr(cuenta, "nombre", None)),
                    _fmt(getattr(cuenta, "apellido_1", None)),
                    _fmt(getattr(cuenta, "apellido_2", None)),
                ] if p
            ) or _fmt(getattr(cuenta, "razon_social", None)) or str(c.cuenta_id)

            lineas = []
            for ln in getattr(c, "lineas", []) or []:
                lineas.append(
                    CuotaLineaOut(
                        concepto=_fmt(getattr(ln, "concepto", "")) or "",
                        descripcion=_fmt(getattr(ln, "descripcion", None)),
                        importe=str(getattr(ln, "importe", "0")),
                        orden=getattr(ln, "orden", 0),
                    )
                )

            items.append(
                CuotaItem(
                    id=str(c.id),
                    direccion_id=str(c.direccion_id),
                    direccion_label=dir_label,
                    cuenta_id=str(c.cuenta_id),
                    propietario_nombre=propietario,
                    estado_pago=str(c.estado_pago),
                    anio=int(c.anio),
                    mes=int(c.mes),
                    importe_total=str(getattr(c, "importe_total", Decimal("0.00"))),
                    fecha_vencimiento=c.fecha_vencimiento.isoformat()
                    if getattr(c, "fecha_vencimiento", None)
                    else None,
                    fecha_pago=c.fecha_pago.isoformat()
                    if getattr(c, "fecha_pago", None)
                    else None,
                    tipo_pago=str(c.tipo_pago),
                    notas=_fmt(getattr(c, "notas", None)),
                    lineas=lineas,
                )
            )

        # Construimos un mensaje legible con la info de cada cuota
        lines = []
        for it in items:
            lineas_txt = "; ".join(
                f"{ln.concepto} ({ln.importe} €)"
                + (f": {ln.descripcion}" if ln.descripcion else "")
                for ln in it.lineas
            ) or "—"
            lines.append(
                f"- {it.anio}/{it.mes:02d} · {it.estado_pago} · {it.importe_total} € "
                f"({it.propietario_nombre}) [dir: {it.direccion_label}] "
                f"venc: {it.fecha_vencimiento or '—'} pago: {it.fecha_pago or '—'} "
                f"tipo: {it.tipo_pago} · líneas: {lineas_txt}"
            )

        message = "Cuotas encontradas:\n" + "\n".join(lines) if lines else "No hay cuotas."

        return ListarCuotasResult(total=len(items), items=items, message=message)

    def build(self) -> List[StructuredTool]:
        tool = StructuredTool.from_function(
            name="listar_cuotas_tool",
            description=(
                "Consulta cuotas de comunidad. Si el usuario no da filtros, LLAMA IGUAL con los valores por defecto "
                "para devolver todas las cuotas disponibles. "
                "Acepta filtros opcionales: dirección, cuenta, año, mes, estado de pago o texto libre en propietario/dirección. "
                "Devuelve siempre el listado con importe, estado, periodo, vencimiento/pago, tipo de pago y líneas de cada cuota. "
                "Úsala en cuanto la intención sea ver cuotas (pendientes, pagadas, impagadas o todas) sin pedir más datos salvo que el usuario lo pida."
            ),
            func=self._listar_cuotas_impl,
            args_schema=ListarCuotasArgs,
            return_schema=ListarCuotasResult,
            metadata={
                "category": "cuotas",
                "domain": "cuotas",
                "write": False,
                "confirmation": "Runtime",
                "is_visible": True,
                "tags": ["cuotas", "cobros", "pagos"],
                "aliases": [
                    "consultar_cuotas",
                    "buscar_cuotas",
                    "ver_cuotas",
                    "listar_cuotas",
                    "estado_cuotas",
                ],
                "level": 1,
                "intent_object": "consultar:cuotas",
                "allowed_procedures": [
                    "consultar:cuotas",
                    "operacion_con_ayuda",
                    "determinar:procedimiento",
                    "*:*",
                ],
                "final_flags": "",
            },
        )
        return [tool]


def build_tools(ctx) -> List[StructuredTool]:
    return CuotasToolFactory(ctx).build()
