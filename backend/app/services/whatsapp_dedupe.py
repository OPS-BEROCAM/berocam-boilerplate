# app/services/dedupe_service.py
from __future__ import annotations

import time
from threading import Lock
from typing import Callable

from cachetools import TTLCache
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
import logging  as log
from sqlalchemy.orm import Session

from app.models.whatsapp_dedupe import WhatsappDedupe  # ajusta la ruta si difiere
from app.core.db import SessionLocal

class MessageDedupeService:
    """
    Dedupe robusto para mensajes WhatsApp (wamid):
      1) Filtro rápido en memoria (TTLCache) para reintentos inmediatos.
      2) Idempotencia fuerte en BD mediante PK (INSERT -> commit).
    """

    def __init__(
        self,
        session_factory: Callable[[], Session],
        *,
        ttl_seconds: int = 600,
        maxsize: int = 20_000,
    ) -> None:
        """
        session_factory: tu SessionLocal (callable que devuelve Session).
        ttl_seconds: TTL del cache en segundos (anti-reintentos de WhatsApp).
        maxsize: tamaño máximo del cache en memoria.
        """
        self._session_factory = session_factory
        self._cache = TTLCache(maxsize=maxsize, ttl=ttl_seconds)
        self._lock = Lock()

    def is_new(self, wamid: str) -> bool:
        """
        Devuelve True si el mensaje es nuevo y debe procesarse.
        Devuelve False si ya fue visto (duplicado).
        """
        if not wamid:
            return False

        now = time.time()

        # 1) Cache in-memory (evita hits repetidos a BD). Thread-safe.
        with self._lock:
            if wamid in self._cache:
                return False
             

        # 2) Garantía fuerte en BD (PK). Usa tu SessionLocal existente.

        try:
            with self._session_factory() as session:
                with session.begin():  # commit/rollback automáticos
                    session.add(WhatsappDedupe(id=wamid))

            # insert OK -> ahora sí cacheamos para evitar pegar a BD de nuevo
            with self._lock:
                self._cache[wamid] = time.time()
            return True


        except IntegrityError:
            session.rollback()
            # Reanota en cache para evitar golpear BD de nuevo
            with self._lock:
                self._cache[wamid] = now
            return False  # PK violada => duplicado
        
        except SQLAlchemyError as e:
        # cualquier otro error de BD: NO dejar marcado en cache
            log.exception("Dedupe insert failed: %s", e)
            return False  # o re-raise si prefieres

    # Helper 
    def is_new_message(self, wamid: str) -> bool:
        return self.is_new(wamid)


dedupe_service = MessageDedupeService(SessionLocal)
