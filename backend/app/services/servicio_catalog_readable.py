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

def build_llm_catalog_readable(
    db: Session,
    empresa_id: UUID,
    *,
    max_chars: Optional[int] = None,
    separador_regla: str = " — ",  # puedes cambiar por " | "
) -> str:
    """
    Genera un catálogo legible para el LLM con este esquema:

    ─────────────────────────────────
    Zonas geográficas (empresa):
      - <Nombre Zona>: <Descripción o —>

    ─────────────────────────────────
    Servicio: <Nombre>  [svc_id: <UUID>]
    Descripción: <Descripción o —>
    Opciones - Reglas de Precio:
      - <Descripción opción>  [opt_id: <UUID>] — <regla> (cada N días)
    ─────────────────────────────────

    - Solo incluye servicios y opciones activos.
    - Ordena servicios por 'orden' ascendente (fallback por nombre); opciones por 'orden' ascendente (fallback por descripción).
    - max_chars (opcional) corta en bloques sin partir a medias (zonas + catálogo).
    """
    out_lines: List[str] = []

    # 1) Zonas geográficas
    zonas_block = _render_zonas(db, empresa_id)
    if max_chars is not None:
        if len("\n".join(out_lines)) + len("\n".join(zonas_block)) > max_chars:
            # Si ni siquiera caben las zonas completas, devolvemos lo que se pueda
            # (aquí priorizamos no cortar dentro del bloque; si quieres, puedes no mostrarlo).
            return "\n".join(out_lines) if out_lines else "\n".join(zonas_block)
    out_lines.extend(zonas_block)

    # 2) Servicios + opciones (activos), con opciones precargadas
    q = (
        select(Servicio)
        .options(selectinload(Servicio.opciones))
        .where(Servicio.empresa_id == empresa_id)
        .where(Servicio.activo == True)  # ✅ SQL Server: se traduce a "= 1"
    )
    servicios: List[Servicio] = db.execute(q).scalars().all()

    # Orden por 'orden' ascendente (fallbacks)
    servicios.sort(key=_orden_key_servicio)

    for s in servicios:
        # Opciones activas + orden por 'orden' ascendente (fallbacks)
        opciones = [o for o in (s.opciones or []) if o.activo]
        opciones.sort(key=_orden_key_opcion)

        bloque: List[str] = []
        bloque.append("─────────")
        bloque.append(f"Servicio: {_nz(s.nombre)}  [svc_id: {s.id}]")
        bloque.append(f"Descripción: {_nz(s.descripcion) or '—'}")
        bloque.append("Opciones - Reglas de Precio:" if opciones else "Opciones: —")

        for o in opciones:
            desc = _nz(o.descripcion)
            regla = _nz(o.regla_precio)
            linea = f"  - {desc}  [opt_id: {o.id}]"
            if regla:
                linea += f"{separador_regla}{regla}"
            # Si hay periodicidad, muéstrala
            if getattr(o, "repetir_cada", None) and o.repetir_cada > 0:
                linea += f" (cada {o.repetir_cada} días)"
            bloque.append(linea)

        bloque.append("")

        if max_chars is not None:
            projected_len = len("\n".join(out_lines)) + len("\n".join(bloque))
            if projected_len > max_chars:
                break

        out_lines.extend(bloque)

    return "\n".join(out_lines) if out_lines else "No hay servicios activos."

