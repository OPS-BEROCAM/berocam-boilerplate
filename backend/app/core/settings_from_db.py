from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional, List
from uuid import UUID
import threading

from sqlalchemy.orm import Session
from sqlalchemy import select

from app.models.empresa import Empresa
from app.models.role import Role
from app.models.llm_function import LlmFunction
from app.models.empresa_function import EmpresaFunction
from app.utils.logger import logger


@dataclass
class _SettingsFromDBState:
    """
    Estado cacheado de configuración leída desde BBDD.

    - empresa_dominio_to_id: cachea ids de empresa por dominio (ej. "nestor").
    - role_slug_to_id: cachea ids de roles por slug (ej. "admin").
    - empresa_id_to_function_codes: cache de funciones por empresa
    """
    empresa_dominio_to_id: Dict[str, UUID] = field(default_factory=dict)
    role_slug_to_id: Dict[str, UUID] = field(default_factory=dict)
    empresa_id_to_function_codes: Dict[UUID, List[str]] = field(default_factory=dict)


class SettingsFromDB:
    """
    Helper singleton-like, perezoso (lazy) y con caché en memoria para
    configuración que viene de la base de datos.

    Uso típico:
        nestor_id = SettingsFromDB.get_nestor_empresa_id(db)

    Notas:
    - Cachea por proceso (si tienes varios workers, cada uno tendrá su copia).
    - Usa locking para ser thread-safe.
    """

    _state = _SettingsFromDBState()
    _lock = threading.Lock()

    # ---------------------------------------------------------
    # Genérico: empresas por dominio
    # ---------------------------------------------------------

    @classmethod
    def get_empresa_id_by_dominio(cls, db: Session, dominio: str) -> UUID:
        """
        Devuelve el id de empresa para un dominio dado, cacheando el resultado.

        Lanza RuntimeError si la empresa no existe.
        """
        cache = cls._state.empresa_dominio_to_id

        # 1) Cache rápida sin lock
        if dominio in cache:
            return cache[dominio]

        # 2) Doble comprobación con lock
        with cls._lock:
            if dominio in cache:
                return cache[dominio]

            empresa_id: Optional[UUID] = db.scalar(
                select(Empresa.id).where(Empresa.dominio == dominio)
            )
            if empresa_id is None:
                raise RuntimeError(
                    f"No se encontró ninguna empresa con dominio='{dominio}' en la base de datos"
                )

            cache[dominio] = empresa_id
            logger.debug(
                "SettingsFromDB: cacheada empresa dominio='%s' con id=%s",
                dominio,
                empresa_id,
            )
            return empresa_id

    # Helper específico: Nestor (ajusta el dominio real que uses)
    @classmethod
    def get_nestor_empresa_id(cls, db: Session) -> UUID:
        """
        Devuelve el id de la empresa 'nestor', usando la cache interna.
        Ajusta el string 'nestor' al valor real de Empresa.dominio.
        """
        return cls.get_empresa_id_by_dominio(db, dominio="nestor")

    # ---------------------------------------------------------
    # Funciones LLM / funcionalidades por empresa
    # ---------------------------------------------------------

    @classmethod
    def get_empresa_function_codes(
        cls,
        db: Session,
        empresa_id: UUID,
    ) -> list[str]:
        """
        Devuelve la lista de códigos de función (strings) que tiene habilitados
        una empresa concreta, cacheando el resultado.

        Los códigos son típicamente cosas como 'accesos.crear_acceso',
        'cuentas_facturacion.listar_clientes', etc.
        """
        cache = cls._state.empresa_id_to_function_codes

        # 1) cache rápida sin lock
        if empresa_id in cache:
            return cache[empresa_id]

        # 2) doble comprobación con lock
        with cls._lock:
            if empresa_id in cache:
                return cache[empresa_id]

            stmt = (
                select(LlmFunction.code)
                .join(
                    EmpresaFunction,
                    EmpresaFunction.function_id == LlmFunction.id,
                )
                .where(EmpresaFunction.empresa_id == empresa_id)
                # Solo funciones habilitadas para esa empresa
                .where(EmpresaFunction.is_enabled == True)
                # Solo funciones activas en catálogo
                .where(LlmFunction.is_active == True)
            )

            # list(...) para materializar; dict.fromkeys para deduplicar preservando orden
            codes = list(dict.fromkeys(db.scalars(stmt)))

            cache[empresa_id] = codes
            logger.info(
                "SettingsFromDB: cacheadas %d funciones para empresa_id=%s",
                len(codes),
                empresa_id,
            )
            return codes

    @classmethod
    def get_empresa_function_codes_by_dominio(
        cls,
        db: Session,
        dominio: str,
    ) -> list[str]:
        """
        Atajo: igual que get_empresa_function_codes pero partiendo del dominio.
        """
        empresa_id = cls.get_empresa_id_by_dominio(db, dominio)
        return cls.get_empresa_function_codes(db, empresa_id)

    @classmethod
    def invalidate_empresa_functions_cache(cls, empresa_id: UUID) -> None:
        """
        Invalida solo la caché de funciones para una empresa concreta.
        Útil tras hacer upsert/delete de EmpresaFunction.
        """
        with cls._lock:
            if empresa_id in cls._state.empresa_id_to_function_codes:
                cls._state.empresa_id_to_function_codes.pop(empresa_id, None)
                logger.info(
                    "SettingsFromDB: invalidada caché de funciones para empresa_id=%s",
                    empresa_id,
                )

    # ---------------------------------------------------------
    # Utilidades
    # ---------------------------------------------------------

    @classmethod
    def reset_cache(cls) -> None:
        """
        Resetea toda la caché. Útil si se cambian datos de configuración en BBDD
        y quieres forzar recarga.
        """
        with cls._lock:
            cls._state = _SettingsFromDBState()
            logger.info("SettingsFromDB: cache reseteada")

    # ------------------------------------------------------------------------------------------------
    # ROLES desde BBDD (caché separada)
    # ------------------------------------------------------------------------------------------------

    @classmethod
    def get_role_id_by_slug(cls, db: Session, slug: str) -> UUID:
        """
        Devuelve el id del rol para un slug dado (ej: 'admin', 'platform_admin'),
        cacheado.
        """
        cache = cls._state.role_slug_to_id

        # cache de rol: lectura rápida
        if slug in cache:
            return cache[slug]

        with cls._lock:
            if slug in cache:
                return cache[slug]

            role_id: Optional[UUID] = db.scalar(
                select(Role.id).where(Role.name == slug)
            )
            if role_id is None:
                raise RuntimeError(f"No se encontró el rol '{slug}' en BBDD")

            cache[slug] = role_id
            logger.debug(
                "SettingsFromDB: cacheado rol slug='%s' con id=%s",
                slug,
                role_id,
            )
            return role_id

    @classmethod
    def get_platform_admin_role_id(cls, db: Session) -> UUID:
        return cls.get_role_id_by_slug(db, slug="platform_admin")

    @classmethod
    def get_company_admin_role_id(cls, db: Session) -> UUID:
        """
        En tu dominio este rol podría llamarse 'admin', 'tenant_admin', 'gestor', etc.
        Ajusta slug según tu tabla.
        """
        return cls.get_role_id_by_slug(db, slug="admin")
