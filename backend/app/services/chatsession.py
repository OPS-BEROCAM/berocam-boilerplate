from __future__ import annotations

from typing import Optional, Literal, List, Dict, Any, Tuple
from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session
from sqlalchemy import text

from app.schemas import UnifiedSessionResponse, UnifiedSessionItem
from app.models import Empresa


def _local_day_bounds_to_utc(d: date, tz: ZoneInfo) -> Tuple[datetime, datetime]:
    """
    Calcula los límites de un día de calendario en la zona horaria local y los
    convierte a UTC para filtros sargables sobre columnas almacenadas en UTC.

    Retorna:
        (inicio_local_en_UTC, fin_local_en_UTC)
    """
    local_start = datetime.combine(d, time.min).replace(tzinfo=tz)
    local_end = datetime.combine(d, time.max).replace(tzinfo=tz)
    return local_start.astimezone(timezone.utc), local_end.astimezone(timezone.utc)


def _to_local_iso(dt_utc: Optional[datetime], tz: ZoneInfo) -> Optional[str]:
    """
    Convierte un datetime en UTC a un ISO 8601 en hora local, preservando offset.
    Si el parámetro está sin tzinfo, se asume UTC.
    """
    if not dt_utc:
        return None
    if dt_utc.tzinfo is None:
        dt_utc = dt_utc.replace(tzinfo=timezone.utc)
    return dt_utc.astimezone(tz).isoformat()


def _build_full_name(nombre: Optional[str], a1: Optional[str], a2: Optional[str]) -> str:
    """
    Construye un nombre de presentación a partir de nombre y apellidos. Devuelve
    cadena vacía si no hay componentes.
    """
    parts = [p for p in (nombre, a1, a2) if p]
    return " ".join(parts).strip()


def listar_sesiones_unificadas_srv(
    db: Session,
    *,
    empresa: Empresa,
    user_q: Optional[str],
    canal: Optional[str],
    from_date: Optional[date],
    to_date: Optional[date],
    skip: int,
    limit: int,
    order: Literal["asc", "desc"],
) -> UnifiedSessionResponse:
    """
    Lista unificada de sesiones con paginación, ordenación y filtros. Optimizado
    para SQL Server mediante OUTER APPLY para obtener la última actividad por
    sesión a partir del último mensaje.

    Criterios:
      - Filtro por empresa.
      - Filtro opcional por canal.
      - Filtro opcional por texto: nombre, apellidos, canal_id, user_id, sesion_id.
      - Filtro opcional por rango de fechas aplicado sobre la última actividad
        (interpretando las fechas como locales a la empresa y convirtiendo a UTC).
      - Orden por última actividad ascendente o descendente.
      - Paginación por skip/limit con OFFSET/FETCH.

    Consideraciones temporales:
      - La base de datos almacena en UTC.
      - La respuesta expone created_at y last_activity en hora local de la empresa,
        con ISO 8601 y offset explícito.

    Índices recomendados en SQL Server:
      - chat_message(session_id, created_at DESC)
      - chat_session(empresa_id)
      - chat_session(empresa_id, canal) INCLUDE (created_at, user_id, canal_id)
      - chat_session(user_id)
      - chat_session(canal_id)
    """
    tz_name = getattr(empresa, "timezone", None) or "Europe/Madrid"
    tz = ZoneInfo(tz_name)

    where_clauses: List[str] = ["s.empresa_id = :empresa_id"]
    params: Dict[str, Any] = {"empresa_id": str(empresa.id), "skip": skip, "limit": limit}

    if canal and canal.strip().lower() != "all":
        where_clauses.append("LOWER(s.canal) = LOWER(:canal)")
        params["canal"] = canal.strip()

    if user_q and user_q.strip():
        uq_like = f"%{user_q.strip().lower()}%"
        where_clauses.append(
            "("
            "  LOWER(ISNULL(u.nombre, '')) LIKE LOWER(:uq_like)"
            "  OR LOWER(ISNULL(u.apellido_1, '')) LIKE LOWER(:uq_like)"
            "  OR LOWER(ISNULL(u.apellido_2, '')) LIKE LOWER(:uq_like)"
            "  OR LOWER(ISNULL(s.canal_id, '')) LIKE LOWER(:uq_like)"
            "  OR LOWER(ISNULL(u.email, '')) LIKE LOWER(:uq_like)"
           ")"
        )
        print (f"user_q filter applied: {user_q} -> {uq_like}")
        params["uq_like"] = uq_like

    if from_date:
        from_utc, _ = _local_day_bounds_to_utc(from_date, tz)
        where_clauses.append("ISNULL(lm.last_msg_at, s.created_at) >= :from_utc")
        params["from_utc"] = from_utc
    if to_date:
        _, to_utc = _local_day_bounds_to_utc(to_date, tz)
        where_clauses.append("ISNULL(lm.last_msg_at, s.created_at) <= :to_utc")
        params["to_utc"] = to_utc

    where_sql = " AND ".join(where_clauses) if where_clauses else "1=1"
    order_sql = "ASC" if order.lower() == "asc" else "DESC"

    sql_page = text(f"""
        SELECT
            s.id                    AS sesion_id,
            s.user_id               AS user_id,
            u.nombre                AS user_nombre,
            u.apellido_1            AS user_apellido_1,
            u.apellido_2            AS user_apellido_2,
            s.canal                 AS canal,
            s.canal_id              AS canal_id,
            s.created_at            AS created_at,
            ISNULL(lm.last_msg_at, s.created_at) AS last_activity
        FROM chatsession AS s
        LEFT JOIN [user] AS u ON u.id = s.user_id
        OUTER APPLY (
            SELECT TOP (1) m.created_at AS last_msg_at
            FROM chatmessage AS m
            WHERE m.session_id = s.id
            ORDER BY m.created_at DESC
        ) AS lm
        WHERE {where_sql}
        ORDER BY ISNULL(lm.last_msg_at, s.created_at) {order_sql}
        OFFSET :skip ROWS
        FETCH NEXT :limit ROWS ONLY;
    """)

    # Compila la query con los valores reales
    compiled = sql_page.compile(
        compile_kwargs={"literal_binds": True},
        dialect=db.bind.dialect  # importante para formatear según el motor (Postgres, SQL Server, etc.)
    )

    # Reemplaza los parámetros con los valores reales
    query_final = str(compiled.params or compiled)
    for key, val in params.items():
        query_final = query_final.replace(f":{key}", repr(val))

    print(str(compiled))
    rows = db.execute(sql_page, params).mappings().all()

    sql_count = text(f"""
        SELECT COUNT_BIG(*) AS total
        FROM chatsession AS s
        LEFT JOIN [user] AS u ON u.id = s.user_id
        OUTER APPLY (
            SELECT TOP (1) m.created_at AS last_msg_at
            FROM chatmessage AS m
            WHERE m.session_id = s.id
            ORDER BY m.created_at DESC
        ) AS lm
        WHERE {where_sql};
    """)
    total = int(db.execute(sql_count, params).scalar() or 0)

    items: List[UnifiedSessionItem] = []
    for r in rows:
        full_name = _build_full_name(r["user_nombre"], r["user_apellido_1"], r["user_apellido_2"]) or (r["canal_id"] or "Usuario")
        created_local = _to_local_iso(r["created_at"], tz)
        last_local = _to_local_iso(r["last_activity"], tz) or created_local

        items.append(
            UnifiedSessionItem(
                sesion_id=r["sesion_id"],
                user_id=r["user_id"],
                user_full_name=full_name,
                canal=r["canal"],
                canal_id=r["canal_id"],
                created_at_iso=created_local,
                last_activity_iso=last_local,
            )
        )

    return UnifiedSessionResponse(items=items, count=total)
