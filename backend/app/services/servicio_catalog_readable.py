# app/services/servicio_catalog_readable.py
from __future__ import annotations
from typing import Optional, List
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.servicio import Servicio
from app.models.opcion_servicio import OpcionServicio
from app.models.zona_geografica import ZonaGeografica  # ← NUEVO

def _nz(s: Optional[str]) -> str:
    """Normaliza: colapsa espacios y recorta extremos."""
    return " ".join((s or "").split())

def _orden_key_servicio(s: Servicio):
    """
    Key de orden para Servicio:
    - Primero por 'orden' (None al final como +∞)
    - Luego por nombre normalizado (estabilidad)
    - Luego por id (estabilidad absoluta)
    """
    orden = getattr(s, "orden", None)
    orden_norm = orden if isinstance(orden, (int, float)) else float("inf")
    return (orden_norm, _nz(getattr(s, "nombre", "")).lower(), str(getattr(s, "id", "")))

def _orden_key_opcion(o: OpcionServicio):
    """
    Key de orden para Opción:
    - Primero por 'orden' (None al final como +∞)
    - Luego por descripción normalizada
    - Luego por id
    """
    orden = getattr(o, "orden", None)
    orden_norm = orden if isinstance(orden, (int, float)) else float("inf")
    return (orden_norm, _nz(getattr(o, "descripcion", "")).lower(), str(getattr(o, "id", "")))

def _render_zonas(db: Session, empresa_id: UUID) -> List[str]:
    """
    Construye el bloque de Zonas geográficas (nombre + descripción).
    Ordena por 'orden' si existe en el modelo; si no, por nombre.
    """
    # Intentamos ordenar por 'orden' si el modelo lo tiene; si no, por nombre.
    has_orden = hasattr(ZonaGeografica, "orden")
    q = (
        select(ZonaGeografica)
        .where(ZonaGeografica.empresa_id == empresa_id)
    )
    if has_orden:
        q = q.order_by(getattr(ZonaGeografica, "orden").asc(), ZonaGeografica.nombre.asc())
    else:
        q = q.order_by(ZonaGeografica.nombre.asc())

    zonas: List[ZonaGeografica] = db.execute(q).scalars().all()

    lines: List[str] = []
    lines.append("─────────────")
    lines.append("Zonas geográficas (empresa):")
    if not zonas:
        lines.append("  — No hay zonas registradas.")
        lines.append("")  # línea en blanco final del bloque
        return lines

    for z in zonas:
        nombre = _nz(z.nombre)
        desc = _nz(z.descripcion) or "—"
        lines.append(f"  - {nombre}: {desc}")
    lines.append("")  # línea en blanco final del bloque
    return lines


from datetime import datetime, date
from typing import List, Optional
from sqlalchemy import select, or_, and_
from sqlalchemy.orm import Session, selectinload

# Asumo modelos y helpers existentes:
# - Servicio (campos: id, empresa_id, nombre, descripcion, activo, orden, restricciones_cobertura, condiciones_especiales,
#              fecha_inicio, fecha_fin, opciones relationship)
# - Opcion/Tramo con: id, descripcion, activo, orden, regla_precio, repetir_cada
# - _nz(text) -> str que normaliza nulos a "", trim, etc.
# - _orden_key_servicio / _orden_key_opcion si ya existen. Si no, dejo fallback locales.

def _orden_key_fallback(valor_orden, valor_texto):
    """
    Devuelve una tupla de ordenación:
    - Primero por 'orden' (None -> muy grande para ir al final)
    - Luego por texto (casefold) como fallback estable
    """
    orden = valor_orden if (valor_orden is not None) else 10**9
    txt = (valor_texto or "").casefold()
    return (orden, txt)

def _orden_key_servicio(s):
    return _orden_key_fallback(getattr(s, "orden", None), getattr(s, "nombre", None))

def _orden_key_opcion(o):
    return _orden_key_fallback(getattr(o, "orden", None), getattr(o, "descripcion", None))

def _fmt_fecha(d):
    if not d:
        return None
    # soporta date o datetime
    if isinstance(d, datetime):
        d = d.date()
    return d.isoformat()

def build_llm_catalog_readable(
    db: Session,
    empresa_id,
    *,
    max_chars: Optional[int] = None,
    separador_regla: str = " — ",
) -> str:
    """
    Genera un catálogo legible para el LLM:

    ─────────────────────────────────
    Zonas geográficas (empresa):
      - <Nombre Zona>: <Descripción o —>

    ─────────────────────────────────
    Servicio: <Nombre>  [svc_id: <UUID>]
    Descripción: <Descripción o —>
    Vigencia: <YYYY-MM-DD> a <YYYY-MM-DD>   (si aplica)
    Restricciones de cobertura: <texto o —>
    Condiciones especiales: <texto o —>
    Opciones - Reglas de Precio:
      - <Descripción opción>  [opt_id: <UUID>] — <regla> (cada N días)
    ─────────────────────────────────

    - Solo incluye servicios activos en fecha (UTC) y marcados como activos.
    - Ordena servicios y opciones por 'orden' ascendente (fallback por nombre/descripcion).
    - max_chars (opcional) corta en bloques sin partir a medias.
    """

    out_lines: List[str] = []

from datetime import datetime, date
from typing import List, Optional
from sqlalchemy import select, or_, and_
from sqlalchemy.orm import Session, selectinload

def _orden_key_fallback(valor_orden, valor_texto):
    orden = valor_orden if (valor_orden is not None) else 10**9
    txt = (valor_texto or "").casefold()
    return (orden, txt)

def _orden_key_servicio(s):
    return _orden_key_fallback(getattr(s, "orden", None), getattr(s, "nombre", None))

def _orden_key_opcion(o):
    return _orden_key_fallback(getattr(o, "orden", None), getattr(o, "descripcion", None))

def _fmt_fecha(d):
    if not d:
        return None
    if isinstance(d, datetime):
        d = d.date()
    return d.isoformat()

def build_llm_catalog_readable(
    db: Session,
    empresa_id,
    *,
    max_chars: Optional[int] = None,
    separador_regla: str = " — ",
) -> str:
    """
    Genera un catálogo legible para el LLM:

    Introducción general:
      La cobertura de servicios puede ser distinta por zona, por lo que es necesaria la zona asociada a la dirección de servicio para poder tarificar.
      Las restricciones de cobertura indican las zonas incluidas o excluidas y el horarios restringidos por zona.
      Las condiciones especiales deben ser tenidas en cuenta en el cálculo de precios.
      La regla de precio puede ir especificada por zona. Si no hay especificación de Zona, el precio es el mismo en todas las zonas de cobertura.

    ─────────────────────────────────
    Zonas geográficas (empresa):
      - <Nombre Zona>: <Descripción o —>

    ─────────────────────────────────
    Servicio: <Nombre>  [svc_id: <UUID>]
    Descripción: <Descripción o —>
    Vigencia: <YYYY-MM-DD> a <YYYY-MM-DD>   (si aplica)
    Restricciones de cobertura: <texto o —>
    Condiciones especiales: <texto o —>
    Opciones - Reglas de Precio:
      - <Descripción opción>  [opt_id: <UUID>] — <regla> (cada N días)
    ─────────────────────────────────

    - Solo incluye servicios activos en fecha (UTC) y marcados como activos.
    - Ordena servicios y opciones por 'orden' ascendente (fallback por nombre/descripcion).
    - max_chars (opcional) corta en bloques sin partir a medias.
    """

    out_lines: List[str] = []

    # 🔹 0) Texto introductorio
    intro_lines = [
        "La cobertura de servicios puede ser distinta por zona, por lo que es necesaria la zona asociada a la dirección de servicio para poder tarificar.",
        "Las restricciones de cobertura indican las zonas excluidas u horarios restringidos por zona.",
        "Las condiciones especiales deben ser tenidas en cuenta en el cálculo de precios.",
        "La regla de precio puede ir especificada por zona. Si no hay especificación de Zona, el precio es el mismo en todas las zonas de cobertura.",
        "───────────────────────────────",
    ]
    out_lines.extend(intro_lines)

    # 🔹 1) Zonas geográficas
    zonas_block = _render_zonas(db, empresa_id)
    if max_chars is not None:
        if len("\n".join(out_lines)) + len("\n".join(zonas_block)) > max_chars:
            return "\n".join(out_lines) if out_lines else "\n".join(zonas_block)
    out_lines.extend(zonas_block)

    # 🔹 2) Servicios + opciones (activos y dentro del rango de fechas)
    hoy_utc: date = datetime.utcnow().date()

    rango_activo = and_(
        or_(Servicio.fecha_inicio.is_(None), Servicio.fecha_inicio <= hoy_utc),
        or_(Servicio.fecha_fin.is_(None), Servicio.fecha_fin >= hoy_utc),
    )

    q = (
        select(Servicio)
        .options(selectinload(Servicio.opciones))
        .where(Servicio.empresa_id == empresa_id)
        .where(Servicio.activo == True)
        .where(rango_activo)
    )
    servicios: List = db.execute(q).scalars().all()

    servicios.sort(key=_orden_key_servicio)

    for s in servicios:
        # Tramos/opciones activos
        opciones = [o for o in (getattr(s, "opciones", []) or []) if getattr(o, "activo", False)]
        opciones.sort(key=_orden_key_opcion)

        # Fechas formateadas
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
        condiciones = _nz(getattr(s, "condiciones_especiales", None)) or "—"

        bloque: List[str] = []
        bloque.append("─────────")
        bloque.append(f"Servicio: {_nz(getattr(s, 'nombre', None))}  [svc_id: {getattr(s, 'id', '')}]")
        bloque.append(f"Descripción: {_nz(getattr(s, 'descripcion', None)) or '—'}")
        if vigencia:
            bloque.append(f"Vigencia: {vigencia}")
        bloque.append(f"Restricciones de cobertura: {restricciones}")
        bloque.append(f"Condiciones especiales: {condiciones}")
        bloque.append("Opciones - Reglas de Precio:" if opciones else "Opciones: —")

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

        bloque.append("")

        if max_chars is not None:
            projected_len = len("\n".join(out_lines)) + len("\n".join(bloque))
            if projected_len > max_chars:
                break

        out_lines.extend(bloque)
        out_lines.extend(bloque)
        
    print(f"[DEBUG] Catálogo legible generado con {len(out_lines)} líneas.%s")
    return "\n".join(out_lines) if out_lines else "No hay servicios activos."
