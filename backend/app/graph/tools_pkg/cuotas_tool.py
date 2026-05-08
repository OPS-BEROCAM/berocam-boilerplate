from __future__ import annotations

from typing import Dict, List, Optional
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
from app.crud.session_state import crud_session_state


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


def _normalize_lang_code(raw: Optional[str]) -> str:
    lang = str(raw or "es").strip().lower().replace("_", "-")
    return lang.split("-")[0] if lang else "es"


def _resolve_ctx_lang(ctx: object) -> str:
    if isinstance(ctx, dict):
        raw_lang = ctx.get("lang")
        if isinstance(raw_lang, str) and raw_lang.strip():
            return _normalize_lang_code(raw_lang)

        ctx_refs = ctx.get("refs") or {}
        refs_lang = ctx_refs.get("lang")
        if isinstance(refs_lang, str) and refs_lang.strip():
            return _normalize_lang_code(refs_lang)

        session_id = ctx.get("session_id")
        db = ctx.get("db")
        if session_id and db is not None:
            try:
                snap = crud_session_state.get_state(db, session_id) or {}
                snap_lang = str(snap.get("lang") or "").strip()
                if snap_lang:
                    return _normalize_lang_code(snap_lang)
            except Exception:
                pass

    return "es"


def _cuotas_texts(lang: str) -> Dict[str, str]:
    return {
        "es": {
            "found": "Cuotas encontradas:",
            "none": "No hay cuotas.",
            "address": "dir",
            "due": "venc",
            "payment": "pago",
            "type": "tipo",
            "lines": "líneas",
            "no_value": "—",
            "community_fee": "Cuota comunidad",
        },
        "en": {
            "found": "Installments found:",
            "none": "No installments found.",
            "address": "addr",
            "due": "due",
            "payment": "payment",
            "type": "type",
            "lines": "lines",
            "no_value": "—",
            "community_fee": "Community fee",
        },
        "fr": {
            "found": "Charges trouvées :",
            "none": "Aucune charge trouvée.",
            "address": "adr",
            "due": "échéance",
            "payment": "paiement",
            "type": "type",
            "lines": "lignes",
            "no_value": "—",
            "community_fee": "Charge de copropriété",
        },
    }.get(lang, {
        "found": "Cuotas encontradas:",
        "none": "No hay cuotas.",
        "address": "dir",
        "due": "venc",
        "payment": "pago",
        "type": "tipo",
        "lines": "líneas",
        "no_value": "—",
        "community_fee": "Cuota comunidad",
    })


def _translate_estado_cuota(raw: Optional[str], lang: str) -> str:
    value = str(raw or "").strip().split(".")[-1]
    return {
        "es": {
            "pendiente": "pendiente",
            "pagada": "pagada",
            "impagada": "impagada",
            "anulada": "anulada",
        },
        "en": {
            "pendiente": "pending",
            "pagada": "paid",
            "impagada": "unpaid",
            "anulada": "cancelled",
        },
        "fr": {
            "pendiente": "en attente",
            "pagada": "payée",
            "impagada": "impayée",
            "anulada": "annulée",
        },
    }.get(lang, {}).get(value, value or str(raw or ""))


def _translate_tipo_pago(raw: Optional[str], lang: str) -> str:
    value = str(raw or "").strip().split(".")[-1]
    return {
        "es": {
            "sin_definir": "sin definir",
            "domiciliacion": "domiciliación",
            "transferencia": "transferencia",
            "bizum": "bizum",
            "efectivo": "efectivo",
            "tarjeta": "tarjeta",
            "otro": "otro",
        },
        "en": {
            "sin_definir": "not set",
            "domiciliacion": "direct debit",
            "transferencia": "bank transfer",
            "bizum": "bizum",
            "efectivo": "cash",
            "tarjeta": "card",
            "otro": "other",
        },
        "fr": {
            "sin_definir": "non défini",
            "domiciliacion": "prélèvement automatique",
            "transferencia": "virement bancaire",
            "bizum": "bizum",
            "efectivo": "espèces",
            "tarjeta": "carte",
            "otro": "autre",
        },
    }.get(lang, {}).get(value, value or str(raw or ""))


def _translate_line_text(raw: Optional[str], lang: str) -> Optional[str]:
    value = _fmt(raw)
    if not value:
        return None
    known = {
        "Cuota comunidad": {
            "es": "Cuota comunidad",
            "en": "Community fee",
            "fr": "Charge de copropriété",
        },
        "Cuota mes": {
            "es": "Cuota mes",
            "en": "Monthly fee",
            "fr": "Charge mensuelle",
        },
        "Gastos reparaciones": {
            "es": "Gastos reparaciones",
            "en": "Repair expenses",
            "fr": "Frais de réparation",
        },
        "reparaciones fuera cuota": {
            "es": "reparaciones fuera cuota",
            "en": "repairs outside the regular fee",
            "fr": "réparations hors charge régulière",
        },
    }
    return known.get(value, {}).get(lang, value)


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
        lang = _resolve_ctx_lang(self.ctx)
        texts = _cuotas_texts(lang)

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
                f"{_translate_line_text(ln.concepto, lang) or ln.concepto} ({ln.importe} €)"
                + (
                    f": {_translate_line_text(ln.descripcion, lang) or ln.descripcion}"
                    if ln.descripcion else ""
                )
                for ln in it.lineas
            ) or texts["no_value"]
            lines.append(
                f"- {it.anio}/{it.mes:02d} · {_translate_estado_cuota(it.estado_pago, lang)} · {it.importe_total} € "
                f"({it.propietario_nombre}) [{texts['address']}: {it.direccion_label}] "
                f"{texts['due']}: {it.fecha_vencimiento or texts['no_value']} "
                f"{texts['payment']}: {it.fecha_pago or texts['no_value']} "
                f"{texts['type']}: {_translate_tipo_pago(it.tipo_pago, lang)} · "
                f"{texts['lines']}: {lineas_txt}"
            )

        message = texts["found"] + "\n" + "\n".join(lines) if lines else texts["none"]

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
