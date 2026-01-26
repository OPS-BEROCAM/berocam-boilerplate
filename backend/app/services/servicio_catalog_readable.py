# app/services/servicio_catalog_readable.py
from __future__ import annotations

from datetime import datetime, date, timezone, time
from typing import Optional, List
from uuid import UUID
import json

from sqlalchemy import select, or_, and_, true, cast, Date
from sqlalchemy.orm import Session, selectinload

from app.models.empresa import Empresa
from app.models.servicio import Servicio
from app.models.opcion_servicio import OpcionServicio
from app.models.zona_geografica import ZonaGeografica
from app.services.cache_service import CacheCentral
from app.utils.logger import logger

# ---------------------------
# Helpers
# ---------------------------
def _nz(s: Optional[str]) -> str:
    """Normaliza: colapsa espacios y recorta extremos."""
    return " ".join((s or "").split())

def _orden_key_fallback(valor_orden, valor_texto):
    """Orden: primero 'orden' (None al final), luego texto (estable)."""
    orden = valor_orden if (valor_orden is not None) else 10**9
    txt = (valor_texto or "").casefold()
    return (orden, txt)

def _orden_key_servicio(s: Servicio):
    return _orden_key_fallback(getattr(s, "orden", None), getattr(s, "nombre", None))

def _orden_key_opcion(o: OpcionServicio):
    return _orden_key_fallback(getattr(o, "orden", None), getattr(o, "descripcion", None))

def _fmt_fecha(d: Optional[date | datetime]) -> Optional[str]:
    if not d:
        return None
    if isinstance(d, datetime):
        d = d.date()
    return d.isoformat()

def _fmt_time(tval: Optional[time]) -> str:
    if not tval:
        return "—"
    return tval.strftime("%H:%M")

def _utc_today_date() -> date:
    """Fecha actual UTC como DATE (para comparar de forma portable con SQL Server)."""
    return datetime.now(timezone.utc).date()

def _render_info_general(db: Session, empresa_id: UUID) -> List[str]:
    info = db.execute(
        select(Empresa.info_general).where(Empresa.id == empresa_id)
    ).scalar_one_or_none()
    info_text = (info or "").strip()
    lines: List[str] = []
    lines.append("[EMPRESA_INFO_GENERAL]")
    lines.append("Informacion general de la empresa:")
    lines.append(info_text or "—")
    lines.append("")
    return lines


# ---------------------------
# Zonas geográficas (siempre)
# ---------------------------
def _render_zonas(db: Session, empresa_id: UUID) -> List[str]:
    """
    Construye el bloque de Zonas geográficas (nombre + descripción).
    Ordena por 'orden' si existe en el modelo; si no, por nombre.
    """
    has_orden = hasattr(ZonaGeografica, "orden")
    q = select(ZonaGeografica).where(ZonaGeografica.empresa_id == empresa_id)
    if has_orden:
        q = q.order_by(getattr(ZonaGeografica, "orden").asc(), ZonaGeografica.nombre.asc())
    else:
        q = q.order_by(ZonaGeografica.nombre.asc())

    zonas: List[ZonaGeografica] = db.execute(q).scalars().all()

    lines: List[str] = []
    lines.append("───────────────────────────────")
    lines.append("Zonas de cobertura:")
    if not zonas:
        lines.append("  — No hay zonas registradas.")
        lines.append("")  # línea en blanco final del bloque
        return lines

    for z in zonas:
        nombre = _nz(z.nombre)
        desc = _nz(z.descripcion) or "—"
        lines.append(f"  - {nombre}: {desc}")
        lines.append(f"    Horario L-V: {_fmt_time(z.jornada_inicio)} a {_fmt_time(z.jornada_fin)}")
        if z.sabado_habil:
            lines.append(f"    Sabado: {_fmt_time(z.sabado_inicio)} a {_fmt_time(z.sabado_fin)}")
        else:
            lines.append("    Sabado: no habil")
        if z.domingo_habil:
            lines.append(f"    Domingo: {_fmt_time(z.domingo_inicio)} a {_fmt_time(z.domingo_fin)}")
        else:
            lines.append("    Domingo: no habil")
        if z.festivo_habil:
            lines.append(f"    Festivo: {_fmt_time(z.festivo_inicio)} a {_fmt_time(z.festivo_fin)}")
        else:
            lines.append("    Festivo: no habil")

    lines.append("Verifica por tu conocimiento que las direcciones proporcionadas por el usuario estén dentro de las zonas de cobertura registradas.")   
    lines.append("Si no estás seguro puedes pedir al usuario que confirme la zona asociada a su dirección.")   
    lines.append("")  # línea en blanco final del bloque
    return lines


# ---------------------------
# Caché del catálogo de negocio
# ---------------------------
def catalogo_pricing_cache_key(empresa_id: UUID | str) -> str:
    """Clave única para cachear el catálogo de negocio/pricing por empresa."""
    return f"CatalogoPricingParams2{empresa_id}"


def invalidate_business_catalog_cache(db: Session, empresa_id: UUID | str) -> None:
    """
    Invalida el catálogo de negocio (pricing params) en memoria y base de datos.
    Úsalo tras crear/actualizar/borrar servicios, opciones o recursos relacionados.
    """
    key = catalogo_pricing_cache_key(empresa_id)
    CacheCentral.invalidate(db, key)
    # Limpieza defensiva por prefijo en caso de claves ampliadas
    CacheCentral.clear_like(db, f"{key}%")


# ---------------------------
# Constructor principal
# ---------------------------
def build_llm_catalog_readable(
    db: Session,
    empresa_id: UUID,
    *,
    max_chars: int = 0,                # 0 => sin límite
    separador_regla: str = " — ",
) -> str:
    """
    Genera un catálogo legible para el LLM.

    Siempre incluye:
    ─────────────────────────────────
    Zonas geográficas (empresa):
      - <Nombre Zona>: <Descripción o —>

    Por cada servicio activo:
    ─────────────────────────────────
    Servicio: <Nombre>  [svc_id: <UUID>]
    Descripción: <Descripción o —>
    Vigencia: <YYYY-MM-DD> a <YYYY-MM-DD>   (si aplica)
    Restricciones de cobertura: <texto o —>
    Condiciones especiales: <texto o —>
    Opciones - Reglas de Precio:
      - <Descripción opción>  [opt_id: <UUID>] — <regla> (cada N días)

    Reglas:
      - Solo incluye servicios activos en fecha (UTC) y con flag activo.
      - Ordena servicios y opciones por 'orden' (fallback por nombre/descripcion).
      - max_chars=0 no pone límites; si >0, corta por BLOQUES completos (no parte servicios).
    """
    out_lines: List[str] = []

    # 0) Intro corta
    intro_lines = [
        "[BUSINESS CATALOG]"
        "La cobertura de servicios puede ser distinta por zona; es necesaria la zona asociada a la dirección de servicio para tarificar.",
        "Las restricciones de cobertura indican zonas excluidas u horarios restringidos por zona.",
        "Las condiciones especiales deben considerarse en el cálculo de precios.",
        "La regla de precio puede ir especificada por zona. Si no hay zona específica, aplica a todas las zonas de cobertura. ",
        "++",
    ]
    out_lines.extend(intro_lines)

    # 1) Zonas geográficas (SIEMPRE)
    zonas_block = _render_zonas(db, empresa_id)
    if max_chars > 0 and len("\n".join(out_lines + zonas_block)) > max_chars:
        result = "\n".join(out_lines).rstrip()
        return result
    out_lines.extend(zonas_block)

    # 2) Servicios + opciones (activos y en rango) — robusto para SQL Server
    #    - Booleano: == true() => "= 1"
    #    - Fechas: comparamos cast(columna AS DATE) con hoy UTC (DATE), válido para DATE o DATETIME en SQL Server
    hoy_utc_date = _utc_today_date()
    rango_activo = and_(
        or_(Servicio.fecha_inicio.is_(None), cast(Servicio.fecha_inicio, Date) <= hoy_utc_date),
        or_(Servicio.fecha_fin.is_(None),    cast(Servicio.fecha_fin,    Date) >= hoy_utc_date),
    )

    q = (
        select(Servicio)
        .options(selectinload(Servicio.opciones))
        .where(Servicio.empresa_id == empresa_id)
        .where(Servicio.activo == true())     # SQL Server => "= 1"
        .where(rango_activo)
    )
    servicios: List[Servicio] = db.execute(q).scalars().all()
    servicios.sort(key=_orden_key_servicio)

    # 3) Render por servicio
    for s in servicios:
        # Opciones activas ordenadas
        opciones = [o for o in (getattr(s, "opciones", []) or []) if getattr(o, "activo", False)]
        opciones.sort(key=_orden_key_opcion)

        # Vigencia formateada
        fi = _fmt_fecha(getattr(s, "fecha_inicio", None))
        ff = _fmt_fecha(getattr(s, "fecha_fin", None))
        vigencia = None
        if fi or ff:
            if fi and ff:
                vigencia = f"{fi} a {ff}"
            elif fi:
                vigencia = f"desde {fi}"
            elif ff:
                vigencia = f"hasta {ff}"

        restricciones = _nz(getattr(s, "restricciones_cobertura", None)) or "—"
        condiciones   = _nz(getattr(s, "condiciones_especiales", None)) or "—"

        bloque: List[str] = []
        bloque.append("+-+")
        bloque.append(f"Servicio: {_nz(getattr(s, 'nombre', None))}  [svc_id: {getattr(s, 'id', '')}]")
        bloque.append(f"Descripción: {_nz(getattr(s, 'descripcion', None)) or '—'}")
        if vigencia:
            bloque.append(f"Vigencia: {vigencia}")
        bloque.append(f"Restricciones cobertura: {restricciones}")
        bloque.append(f"Condiciones especiales: {condiciones}")

        if opciones:
            bloque.append(f"Opciones - Reglas de Precio:{_nz(getattr(s, 'nombre', None))} ")
            for o in opciones:
                desc = _nz(getattr(o, "descripcion", None))
                regla = _nz(getattr(o, "regla_precio", None))
                linea = f"  - {desc}  [opt_id: {getattr(o, 'id', '')}]"
                if regla:
                    linea += f"{separador_regla}{regla}"
                repetir_cada = getattr(o, "repetir_cada", None)
                if isinstance(repetir_cada, int) and repetir_cada > 0:
                    linea += f" (cada {repetir_cada} días)"
                bloque.append(linea)
        else:
            bloque.append("Opciones: —")

        bloque.append("")  # separación final del servicio

        # Respeta max_chars por bloque completo (si max_chars > 0)
        if max_chars > 0 and len("\n".join(out_lines + bloque)) > max_chars:
            break

        out_lines.extend(bloque)

    result = "\n".join(out_lines).rstrip() if out_lines else "No hay servicios activos."
    logger.info("CATALOGO:\n {results}", extra = {"topic":"service_cat"})
    return result





def build_llm_catalog_pricing_params2(
    db: Session,
    empresa_id: UUID,
    *,
    max_chars: int = 0,
) -> str:
    """
    Variante 2: Igual objetivo (pricing) pero explícitamente NO incluye opciones ni reglas de precio.
    Solo aporta pricing_params declarados por servicio (JSON).
    """
    out_lines: List[str] = []
    intro_lines = [
        *(_render_info_general(db, empresa_id)),
        "[BUSINESS CATALOG]",
        "Se incluyen los serviciosd disponibles  y  sus pricing_params declarados."
    ]
    out_lines.extend(intro_lines)

    zonas_block = _render_zonas(db, empresa_id)
    if max_chars > 0 and len("\n".join(out_lines + zonas_block)) > max_chars:
        result = "\n".join(out_lines).rstrip()
        logger.info("[CATALOGO_PRICING_PARAMS2]\n%s", result, extra={"topic": "service_cat_pricing"})
        return result
    out_lines.extend(zonas_block)

    hoy_utc_date = _utc_today_date()
    rango_activo = and_(
        or_(Servicio.fecha_inicio.is_(None), cast(Servicio.fecha_inicio, Date) <= hoy_utc_date),
        or_(Servicio.fecha_fin.is_(None),    cast(Servicio.fecha_fin,    Date) >= hoy_utc_date),
    )

    q = (
        select(Servicio)
        .where(Servicio.empresa_id == empresa_id)
        .where(Servicio.activo == true())
        .where(rango_activo)
    )
    servicios: List[Servicio] = db.execute(q).scalars().all()
    servicios.sort(key=_orden_key_servicio)

    for s in servicios:
        fi = _fmt_fecha(getattr(s, "fecha_inicio", None))
        ff = _fmt_fecha(getattr(s, "fecha_fin", None))
        vigencia = None
        if fi or ff:
            if fi and ff:
                vigencia = f"{fi} a {ff}"
            elif fi:
                vigencia = f"desde {fi}"
            elif ff:
                vigencia = f"hasta {ff}"

        pricing_params = getattr(s, "pricing_params", None)
        pricing_str = json.dumps(pricing_params, ensure_ascii=True) if pricing_params else "—"
        post_params = getattr(s, "post_pricing_params", None)
        post_params_str = json.dumps(post_params, ensure_ascii=True) if post_params else "—"
        tipo_facturacion = _nz(getattr(s, "tipo_facturacion", None)) or "—"
        cobertura = _nz(getattr(s, "restricciones_cobertura", None)) or "—"

        bloque: List[str] = []
        bloque.append("+-+")
        bloque.append(f"Servicio: {_nz(getattr(s, 'nombre', None))}  [svc_id: {getattr(s, 'id', '')}]")
        bloque.append(f"Descripción: {_nz(getattr(s, 'descripcion', None)) or '—'}")
        if vigencia:
            bloque.append(f"Vigencia: {vigencia}")
        bloque.append(f"Tipo facturacion: {tipo_facturacion}")
        bloque.append(f"Cobertura: {cobertura}")
        bloque.append("pricing_params (parámetros para pricing en JSON declarativo):")
        bloque.append(f"  payload: {pricing_str}")
        bloque.append("post_pricing_params (parámetros para condiciones especiales en JSON declarativo:")
        bloque.append(f"  payload: {post_params_str}")
        bloque.append("")

        if max_chars > 0 and len("\n".join(out_lines + bloque)) > max_chars:
            break

        out_lines.extend(bloque)

    result = "\n".join(out_lines).rstrip() if out_lines else "No hay servicios activos."
    logger.info("[CATALOGO_PRICING_PARAMS2]\n%s", result, extra={"topic": "service_cat"})
    return result
