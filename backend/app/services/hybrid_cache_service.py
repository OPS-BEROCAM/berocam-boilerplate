# app/services/hybrid_cache_service.py

import json
from datetime import datetime, timedelta
from cachetools import TTLCache
from sqlalchemy.orm import Session
from typing import Any, Callable, Optional, Type

from sqlalchemy.exc import IntegrityError

from app.models.cache_store import CacheStore

class HybridCacheService:
    """
    Servicio de caché híbrido (memoria + base de datos).

    Este servicio combina una caché en memoria (TTLCache) con una persistencia
    en base de datos (tabla CacheStore) para almacenar valores serializados.
    Esto permite acceso rápido a datos comunes en memoria, pero con
    persistencia para consultas posteriores cuando la caché en memoria expira.

    Atributos:
        memory_cache (TTLCache): Caché en memoria con TTL configurable.
        default_ttl (int): Tiempo de vida por defecto (en segundos) de cada clave.
    """

    def __init__(self, maxsize=500, default_ttl=300):
        """
        Inicializa el servicio de caché híbrido.

        Args:
            maxsize (int): Número máximo de elementos que puede guardar la caché en memoria.
            default_ttl (int): Tiempo de vida por defecto (en segundos) para los valores en caché.
        """
        self.memory_cache = TTLCache(maxsize=maxsize, ttl=default_ttl)
        self.default_ttl = default_ttl

    def get(self, db: Session, key: str, *, persist: bool = True):
        """
        Obtiene un valor de la caché (primero memoria, luego base de datos).

        Args:
            db (Session): Sesión de base de datos SQLAlchemy.
            key (str): Clave del elemento en caché.

        Returns:
            Any: Valor almacenado en caché, o None si no existe o está expirado.
        """
        if key in self.memory_cache:
            return self.memory_cache[key]

        if not persist:
            return None

        cache_entry = db.query(CacheStore).filter(CacheStore.key == key).first()
        if cache_entry:
            # Si la entrada está expirada, la eliminamos
            if cache_entry.expires_at and cache_entry.expires_at < datetime.utcnow():
                db.delete(cache_entry)
                db.commit()
                return None
            value = json.loads(cache_entry.value)
            self.memory_cache[key] = value  # Restauramos el valor en memoria
            return value
        return None

    def set(self, db: Session, key: str, value: Any, ttl: Optional[int] = None, *, persist: bool = True):
        """
        Establece un valor en la caché (memoria + base de datos).

        Args:
            db (Session): Sesión de base de datos SQLAlchemy.
            key (str): Clave del elemento a guardar.
            value (Any): Valor a almacenar (se serializa en JSON).
            ttl (Optional[int]): Tiempo de vida (en segundos). Si no se indica, se usa default_ttl.
        """
        expires = datetime.utcnow() + timedelta(seconds=ttl or self.default_ttl)
        value_str = json.dumps(value)

        # Guardar en memoria
        self.memory_cache[key] = value

        if not persist:
            return

        # Guardar en base de datos (upsert básico, resistente a carreras)
        try:
            cache_entry = db.query(CacheStore).filter(CacheStore.key == key).first()
            if cache_entry:
                cache_entry.value = value_str
                cache_entry.expires_at = expires
            else:
                cache_entry = CacheStore(key=key, value=value_str, expires_at=expires)
                db.add(cache_entry)
            db.commit()
        except IntegrityError:
            # Otra transacción insertó la misma clave entre nuestro check y el commit.
            # Reintentamos como update.
            db.rollback()
            cache_entry = db.query(CacheStore).filter(CacheStore.key == key).first()
            if cache_entry:
                cache_entry.value = value_str
                cache_entry.expires_at = expires
                db.commit()
            else:
                # Si sigue sin existir, último intento de insert para evitar perder el valor.
                cache_entry = CacheStore(key=key, value=value_str, expires_at=expires)
                db.add(cache_entry)
                db.commit()

    def invalidate(self, db: Session, key: str):
        """
        Elimina un valor específico de la caché.

        Args:
            db (Session): Sesión de base de datos SQLAlchemy.
            key (str): Clave del elemento a eliminar.
        """
        if key in self.memory_cache:
            del self.memory_cache[key]
        db.query(CacheStore).filter(CacheStore.key == key).delete()
        db.commit()

    def clear(self, db: Session):
        """
        Limpia completamente la caché (memoria y base de datos).

        Args:
            db (Session): Sesión de base de datos SQLAlchemy.
        """
        self.memory_cache.clear()
        db.query(CacheStore).delete()
        db.commit()

    def get_or_set(
        self,
        db: Session,
        key: str,
        compute_fn: Callable[[], Any],
        ttl: Optional[int] = None,
        model: Optional[Type] = None,
        *,
        persist: bool = True,
    ):
        """
        Obtiene un valor de la caché o lo calcula si no existe, guardándolo después.

        Args:
            db (Session): Sesión de base de datos SQLAlchemy.
            key (str): Clave de la caché.
            compute_fn (Callable[[], Any]): Función para calcular el valor si no existe en caché.
            ttl (Optional[int]): Tiempo de vida en segundos. Si no se pasa, se usa default_ttl.
            model (Optional[Type]): Clase Pydantic (o similar) para validar/deserializar el valor.

        Returns:
            Any: El valor obtenido o calculado (posiblemente convertido a `model`).
        """
        value = self.get(db, key, persist=persist)
        if value is not None:
            
            return (
                [model.model_validate(v) for v in value]
                if model and isinstance(value, list)
                else model.model_validate(value)
                if model
                else value
            )

        # Cache miss: calculamos el valor
        result = compute_fn()

        # Convertimos el resultado para almacenar
        cache_value = (
            [v.model_dump() for v in result]
            if model and isinstance(result, list)
            else result.model_dump()
            if model
            else result
        )
        self.set(db, key, cache_value, ttl, persist=persist)
        return result

    def clear_like(self, db: Session, pattern: str):
            """
            Elimina todas las entradas de caché (memoria + base de datos)
            cuya key coincida con un patrón LIKE SQL.

            Ejemplo:
                clear_like(db, "prompt_blocks:%")

            Args:
                db (Session): Sesión SQLAlchemy.
                pattern (str): Patrón SQL LIKE (por ejemplo 'prompt_blocks:%').
            """
            # 1. Borrar en memoria todas las claves coincidentes
            keys_to_delete = [k for k in self.memory_cache if k.startswith(pattern.rstrip('%'))]
            for k in keys_to_delete:
                del self.memory_cache[k]

            # 2. Borrar en base de datos (más preciso; usa LIKE real)
            db.query(CacheStore).filter(CacheStore.key.like(pattern)).delete(synchronize_session=False)
            
            db.commit()
