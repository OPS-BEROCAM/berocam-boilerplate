# app/services/servicio_catalog_readable.py
from __future__ import annotations
from typing import Optional, List
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.servicio import Servicio
from app.models.opcion_servicio import OpcionServicio


def _nz(s: Optional[str]) -> str:
    """Normaliza: colapsa espacios y recorta extremos."""
    return " ".join((s or "").split())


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
    Servicio: <Nombre>  [svc_id: <UUID>]
    Descripción: <Descripción o —>
    Opciones - Reglas de Precio:
      - <Descripción opción>  [opt_id: <UUID>] — <regla> (cada N días)
    ─────────────────────────────────

    - Solo incluye servicios y opciones activos.
    - Ordena servicios por nombre y opciones por descripción.
    - max_chars (opcional) corta en bloques sin partir a medias.
    """
    q = (
        select(Servicio)
        .options(selectinload(Servicio.opciones))
        .where(Servicio.empresa_id == empresa_id)
        .where(Servicio.activo == True)  # ✅ SQL Server: se traduce a "= 1"
    )
    servicios: List[Servicio] = db.execute(q).scalars().all()
    servicios.sort(key=lambda s: (_nz(s.nombre).lower(), str(s.id)))

    out_lines: List[str] = []

    for s in servicios:
        # Opciones activas
        opciones = [o for o in (s.opciones or []) if o.activo]
        opciones.sort(key=lambda o: (_nz(o.descripcion).lower(), str(o.id)))

        bloque: List[str] = []
        bloque.append("─────────────────────────────────")
        bloque.append(f"Servicio: {_nz(s.nombre)}  [svc_id: {s.id}]")
        bloque.append(f"Descripción: {_nz(s.descripcion) or '—'}")
        bloque.append("Opciones - Reglas de Precio:" if opciones else "Opciones: —")

        for o in opciones:
            desc = _nz(o.descripcion)
            regla = _nz(o.regla_precio)
            linea = f"  - {desc}  [opt_id: {o.id}]"
            if regla:
                linea += f"{separador_regla}{regla}"
            if o.repetir_cada and o.repetir_cada > 0:
                linea += f" (cada {o.repetir_cada} días)"
            bloque.append(linea)

        bloque.append("")

        if max_chars is not None:
            projected_len = len("\n".join(out_lines)) + len("\n".join(bloque))
            if projected_len > max_chars:
                break

        out_lines.extend(bloque)

    return "\n".join(out_lines) if out_lines else "No hay servicios activos."
