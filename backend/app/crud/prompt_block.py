from __future__ import annotations

from typing import List, Optional, Tuple, Union
from uuid import UUID

from sqlalchemy.orm import Session
from sqlalchemy import func
from app.core.settings_from_db import SettingsFromDB
from app.models.prompt_block import PromptBlock
from app.schemas.prompt_block import (
    PromptBlockCreate,
    PromptBlockUpdate,
    PromptBlockQuery,
)

from app.graph.utils.prompt_vars import _cache_key
from app.services.cache_service import CacheCentral
from app.core.enums.prompt_patterns import PatronEnum, AgenteEnum
from app.utils.logger import logger


# -------------------------------------------------------------------
# Utilidad interna: convertir Pydantic/dict a dict plano
# -------------------------------------------------------------------

def _to_data(obj_in: Union[PromptBlockCreate, PromptBlockUpdate, dict]) -> dict:
    """
    Normaliza un objeto de entrada (Pydantic v2 / v1 o dict) a dict plano,
    excluyendo campos no establecidos.
    """
    if isinstance(obj_in, dict):
        return obj_in

    # Pydantic v2
    if hasattr(obj_in, "model_dump"):
        return obj_in.model_dump(exclude_unset=True)

    # Pydantic v1 (por si acaso)
    if hasattr(obj_in, "dict"):
        return obj_in.dict(exclude_unset=True)

    raise TypeError(f"Tipo no soportado para obj_in: {type(obj_in)}")


# -------------------------------------------------------------------
# CRUD de PromptBlock (sin heredar de CRUDBase)
# -------------------------------------------------------------------

class PromptBlockCRUD:
    """
    CRUD específico para PromptBlock, incluyendo helpers de versionado.

    Convenciones (actualizadas):
    - Muchas versiones por combinación lógica
      (empresa_id, pattern, agent, kind).
    - A lo sumo UNA versión activa por combinación lógica
      (empresa_id, pattern, agent, kind).
    - `version` es un número incremental interno.
    - `version_name` es un alias humano para mostrar en UI.
    - `version_comment` documenta los cambios.
    """

    model = PromptBlock

    # ============================================================
    # Métodos básicos
    # ============================================================

    def get(self, db: Session, *, id: UUID) -> Optional[PromptBlock]:
        return db.get(self.model, id)

    def list(
        self,
        db: Session,
        *,
        q: PromptBlockQuery,
    ) -> Tuple[List[PromptBlock], int]:
        """
        Lista PromptBlocks según el filtro PromptBlockQuery y devuelve:
        (items, total).

        NOTA: el orden por defecto está alineado con el uso en UI:
        - pattern
        - agent
        - kind
        - order_index
        - updated_at DESC
        """
        query = db.query(self.model)

        if q.empresa_id is not None:
            query = query.filter(self.model.empresa_id == q.empresa_id)

        if q.kind is not None:
            query = query.filter(self.model.kind == q.kind)

        if q.agent is not None:
            query = query.filter(self.model.agent == q.agent)

        if q.pattern is not None:
            query = query.filter(self.model.pattern == q.pattern)

        if getattr(q, "content_query", None) is not None:
            term = (q.content_query or "").strip()
            if term:
                query = query.filter(
                    func.lower(self.model.content).like(f"%{term.lower()}%")
                )

        if getattr(q, "procedimiento", None) is not None:
            proc = (q.procedimiento or "").strip()
            if proc:
                query = query.filter(
                    func.lower(self.model.procedimiento).like(f"%{proc.lower()}%")
                )

        if q.locale is not None:
            query = query.filter(self.model.locale == q.locale)

        if q.is_active is not None:
            # Importante: == en lugar de .is_(True) por compatibilidad con SQL Server
            query = query.filter(self.model.is_active == q.is_active)

        if q.is_approved is not None:
            query = query.filter(self.model.is_approved == q.is_approved)

        total = query.order_by(None).count()

        items = (
            query
            .order_by(
                self.model.pattern,
                self.model.procedimiento,
                self.model.agent,
                self.model.kind,
                self.model.order_index,
                self.model.updated_at.desc(),
            )
            .offset(q.offset)
            .limit(q.limit)
            .all()
        )

        return items, total

    def create(
        self,
        db: Session,
        *,
        obj_in: PromptBlockCreate,
        deactivate_previous: bool = True,
    ) -> PromptBlock:
        """
        Crea un nuevo PromptBlock.

        Si `deactivate_previous=True` y el nuevo bloque se marca como activo,
        desactiva las versiones previas activas de la MISMA combinación lógica
        (empresa_id, pattern, agent, kind). La nueva versión pasa a estar
        activa y aprobada.

        Nota: en la práctica, las nuevas versiones suelen crearse como
        borrador (is_active=False, is_approved=False) y se activan vía
        /{id}/activate o /activate-approved.
        """
        data = _to_data(obj_in)
        obj = self.model(**data)  # type: ignore[arg-type]
        db.add(obj)
        db.flush()  # para tener id y valores por defecto

        if obj.is_active:
            # Una versión nueva que se crea como activa implica aprobación
            obj.is_approved = True

            if deactivate_previous:
                # Desactivar y des-aprobar cualquier otra versión activa
                # de la misma combinación (empresa_id, pattern, agent, kind)
                query = db.query(self.model).filter(
                    self.model.empresa_id == obj.empresa_id,
                    self.model.pattern == obj.pattern,
                    self.model.procedimiento == obj.procedimiento,
                    self.model.kind == obj.kind,
                    self.model.id != obj.id,
                )

                # Agent
                if obj.agent is None:
                    query = query.filter(self.model.agent.is_(None))
                else:
                    query = query.filter(self.model.agent == obj.agent)

                query.update(
                    {
                        "is_active": False,
                        "is_approved": False,
                    },
                    synchronize_session=False,
                )

        db.commit()
        db.refresh(obj)
        return obj

    def update(
        self,
        db: Session,
        *,
        db_obj: PromptBlock,
        obj_in: PromptBlockUpdate,
    ) -> PromptBlock:
        """
        Actualiza un PromptBlock existente (sin cambiar versión numérica).

        Reglas adicionales (adaptadas a la nueva combinación lógica):
        - Si obj_in.is_active == True, esta versión se convierte en la única
          activa para su combinación (empresa_id, pattern, agent, kind),
          desactivando y des-aprobando las demás.
        - Si obj_in.is_active == False, simplemente se desactiva este bloque;
          is_approved se respeta según el payload.
        - Si no se informa is_active pero cambia la combinación lógica
          (pattern / agent / kind) y el bloque estaba activo, forzamos
          a que se mantenga como la única activa de su nueva combinación.
        """
        data = _to_data(obj_in)

        for field, value in data.items():
            setattr(db_obj, field, value)

        # La combinación lógica ahora es (pattern, procedimiento, agent, kind)
        combo_changed = any(key in data for key in ("pattern", "procedimiento", "agent", "kind"))
        activate_requested = data.get("is_active") is True
        force_activation_due_to_combo_change = (
            db_obj.is_active and combo_changed and data.get("is_active") is not False
        )

        # Si explícitamente se quiere activar esta versión o cambia la combinación activa
        if activate_requested or force_activation_due_to_combo_change:
            # Desactivar y des-aprobar el resto de la familia
            query = db.query(self.model).filter(
                self.model.empresa_id == db_obj.empresa_id,
                self.model.pattern == db_obj.pattern,
                self.model.procedimiento == db_obj.procedimiento,
                self.model.kind == db_obj.kind,
                self.model.id != db_obj.id,
            )

            # Agent
            if db_obj.agent is None:
                query = query.filter(self.model.agent.is_(None))
            else:
                query = query.filter(self.model.agent == db_obj.agent)

            query = query.filter(self.model.is_active == True)  # noqa: E712
            query.update(
                {
                    "is_active": False,
                    "is_approved": False,
                },
                synchronize_session=False,
            )

            db_obj.is_active = True
            db_obj.is_approved = True  # una versión activa siempre está aprobada

        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def delete(self, db: Session, *, db_obj: PromptBlock) -> None:
        db.delete(db_obj)
        db.commit()

    # ============================================================
    # Búsqueda por combinación & helpers de versión
    # ============================================================

    def get_active_by_combo(
        self,
        db: Session,
        *,
        empresa_id: UUID,
        kind: str,
        locale: Optional[str],
        pattern: str,
        procedimiento: str,
        agent: Optional[str] = None,
    ) -> Optional[PromptBlock]:
        """
        Devuelve la versión activa para la combinación lógica
        (empresa_id, pattern, agent, kind). `locale` se usa como filtro
        adicional, pero ya no forma parte de la clave lógica de unicidad.
        """
        query = db.query(self.model).filter(
            self.model.empresa_id == empresa_id,
            self.model.kind == kind,
            self.model.pattern == pattern,
            self.model.procedimiento == procedimiento,
            self.model.is_active == True,  # noqa: E712
        )

        # Locale (opcional, pero no forma parte de la combinación única)
        # Locale: si no se envía, no filtramos (activamos con cualquier locale)
        if locale is not None:
            if locale == "":
                # Considerar tanto NULL como cadena vacía como "sin locale"
                query = query.filter(
                    (self.model.locale.is_(None)) | (self.model.locale == "")
                )
            else:
                query = query.filter(self.model.locale == locale)

        # Agent
        # Agente: si se pasa None → no filtramos (activa para todos los agentes)
        # si se pasa "" explícito → solo los que tienen agent NULL
        if agent is None:
            pass
        elif agent == "":
            query = query.filter(self.model.agent.is_(None))
        else:
            query = query.filter(self.model.agent == agent)

        return query.order_by(self.model.version.desc()).first()

    def get_all_versions_by_combo(
        self,
        db: Session,
        *,
        empresa_id: UUID,
        kind: str,
        locale: Optional[str],
        pattern: str,
        procedimiento: str,
        agent: Optional[str] = None,
    ) -> List[PromptBlock]:
        """
        Devuelve todas las versiones (activas y desactivadas) para la combinación
        lógica (empresa_id, pattern, agent, kind), con `locale` como filtro
        adicional, ordenadas de más reciente a más antigua.
        """
        query = db.query(self.model).filter(
            self.model.empresa_id == empresa_id,
            self.model.kind == kind,
            self.model.pattern == pattern,
            self.model.procedimiento == procedimiento,
        )

        # Locale
        if locale is None or locale == "":
            query = query.filter(self.model.locale.is_(None))
        else:
            query = query.filter(self.model.locale == locale)

        # Agent
        if agent is None or agent == "":
            query = query.filter(self.model.agent.is_(None))
        else:
            query = query.filter(self.model.agent == agent)

        return (
            query.order_by(self.model.version.desc(), self.model.updated_at.desc())
            .all()
        )

    def get_by_combo_and_version(
        self,
        db: Session,
        *,
        empresa_id: UUID,
        kind: str,
        locale: Optional[str],
        version: int,
        pattern: str,
        procedimiento: str,
        agent: Optional[str] = None,
    ) -> Optional[PromptBlock]:
        """
        Devuelve una versión concreta para la combinación lógica
        (empresa_id, pattern, agent, kind) + version, con `locale` como filtro
        adicional.
        """
        query = db.query(self.model).filter(
            self.model.empresa_id == empresa_id,
            self.model.kind == kind,
            self.model.version == version,
            self.model.pattern == pattern,
            self.model.procedimiento == procedimiento,
        )

        # Locale
        if locale is None or locale == "":
            query = query.filter(self.model.locale.is_(None))
        else:
            query = query.filter(self.model.locale == locale)

        # Agent
        if agent is None or agent == "":
            query = query.filter(self.model.agent.is_(None))
        else:
            query = query.filter(self.model.agent == agent)

        return query.first()

    def compute_next_version_for_combo(
        self,
        db: Session,
        *,
        empresa_id: UUID,
        kind: str,
        locale: Optional[str],
        pattern: str,
        procedimiento: str,
        agent: Optional[str] = None,
    ) -> int:
        """
        Calcula el siguiente número de versión para la combinación lógica
        (empresa_id, pattern, agent, kind). `locale` se usa solo como filtro
        para seguir diferenciando, si procede, a nivel de contenido.
        """
        query = db.query(func.max(self.model.version)).filter(
            self.model.empresa_id == empresa_id,
            self.model.kind == kind,
            self.model.pattern == pattern,
            self.model.procedimiento == procedimiento,
        )

        # Locale
        if locale is None or locale == "":
            query = query.filter(self.model.locale.is_(None))
        else:
            query = query.filter(self.model.locale == locale)

        # Agent
        if agent is None or agent == "":
            query = query.filter(self.model.agent == None)  # noqa: E711
        else:
            query = query.filter(self.model.agent == agent)

        max_version = query.scalar() or 0
        return max_version + 1

    def create_new_version_from_existing(
        self,
        db: Session,
        *,
        base_block: PromptBlock,
        content: str,
        version_name: Optional[str],
        version_comment: Optional[str],
        activate: bool = False,
    ) -> PromptBlock:
        """
        Crea una nueva versión para la MISMA combinación lógica
        (empresa_id, pattern, agent, kind) a partir de un bloque existente.

        - Calcula version = max(existing) + 1.
        - Crea la nueva versión inicialmente desactivada y no aprobada.
        - Si activate=True, activa la nueva versión y desactiva el resto.
        """
        new_version = self.compute_next_version_for_combo(
            db,
            empresa_id=base_block.empresa_id,
            kind=base_block.kind,
            locale=base_block.locale,
            pattern=base_block.pattern,
            procedimiento=base_block.procedimiento,
            agent=base_block.agent,
        )

        new_block = self.model(
            empresa_id=base_block.empresa_id,
            kind=base_block.kind,
            agent=base_block.agent,
            pattern=base_block.pattern,
            procedimiento=base_block.procedimiento,
            locale=base_block.locale,
            version=new_version,
            is_active=False,      # siempre empieza desactivada
            is_approved=False,    # y sin aprobar
            order_index=base_block.order_index,
            content=content,
            version_name=version_name,
            version_comment=version_comment,
        )
        db.add(new_block)
        db.flush()  # para obtener id

        if activate:
            # Activa esta versión nueva y desactiva el resto (y des-aprueba las anteriores)
            self._activate_instance(db, prompt_block=new_block, commit=False)

        db.commit()
        db.refresh(new_block)
        return new_block

    def _activate_instance(
        self,
        db: Session,
        *,
        prompt_block: PromptBlock,
        commit: bool = True,
    ) -> PromptBlock:
        """
        Implementación interna: activa una instancia concreta y desactiva
        las demás de su combinación lógica (empresa_id, pattern, agent, kind).
        Además, garantiza que solo ésta queda aprobada en su familia.
        """
        # Desactivar y des-aprobar TODAS las demás versiones de la misma familia
        query = db.query(self.model).filter(
            self.model.empresa_id == prompt_block.empresa_id,
            self.model.pattern == prompt_block.pattern,
            self.model.procedimiento == prompt_block.procedimiento,
            self.model.kind == prompt_block.kind,
            self.model.id != prompt_block.id,
        )

        # Agent
        if prompt_block.agent is None:
            query = query.filter(self.model.agent.is_(None))
        else:
            query = query.filter(self.model.agent == prompt_block.agent)

        query.update(
            {
                "is_active": False,
                "is_approved": False,
            },
            synchronize_session=False,
        )

        # Esta versión queda activa y aprobada
        prompt_block.is_active = True
        prompt_block.is_approved = False
        db.flush()

        if commit:
            db.commit()
            db.refresh(prompt_block)

        return prompt_block

    def activate_by_id(
        self,
        db: Session,
        *,
        id: UUID,
    ) -> Optional[PromptBlock]:
        """
        Activa la versión identificada por id y desactiva el resto de esa
        combinación lógica (empresa_id, pattern, agent, kind).
        Devuelve el bloque activado o None si no existe.
        """
        block: Optional[PromptBlock] = self.get(db, id=id)
        if not block:
            return None

        return self._activate_instance(db, prompt_block=block, commit=True)


    def _invalidate_prompt_cache_for_blocks(
        self,
        db: Session,
        blocks: List[PromptBlock],
    ) -> None:
        """
        Invalida la caché de prompt_blocks solo para las combinaciones
        (empresa, pattern, agent, locale) presentes en los bloques pasados.

        Se apoya en _cache_key para construir exactamente la misma clave
        que usa build_prompt_vars.
        """
        seen_keys: set[str] = set()


        for b in blocks:
            # Si por lo que sea pattern/agent vienen nulos o raros, saltamos
            if not b.pattern or not b.agent:
                continue

            try:
                patron = PatronEnum(b.pattern)
            except ValueError:
                logger.warning("Pattern '%s' no está en PatronEnum, no se invalida cache.", b.pattern)
                continue

            try:
                agente = AgenteEnum(b.agent)
            except ValueError:
                logger.warning("Agent '%s' no está en AgenteEnum, no se invalida cache.", b.agent)
                continue

            key = _cache_key(
                empresa_id=str(b.empresa_id) if b.empresa_id else None,
                locale=b.locale,
                patron=patron,
                agente=agente,
                procedimiento=b.procedimiento or "base",
            )

            if key in seen_keys:
                continue

            try:
                CacheCentral.invalidate(db, key)
                seen_keys.add(key)
                logger.info("Prompt cache invalidada para key=%s", key)
            except Exception:
                logger.exception("Error borrando clave de caché de prompt_blocks: %s", key)



    # ============================================================
    # Activación en bloque: "activar todo lo aprobado"
    # ============================================================

    def activate_all_approved(
        self,
        db: Session,
        *,
        empresa_id: UUID,
        agent: Optional[str] = None,
        pattern: Optional[str] = None,
        procedimiento: Optional[str] = None,
        locale: Optional[str] = None,
    ) -> List[PromptBlock]:
        """
        Activa SOLO la última versión aprobada (is_approved = True)
        por combinación lógica (pattern, kind) dentro de la empresa y
        el agente dados, para un pattern concreto (o 'default' si no se
        especifica).

        Para cada (pattern, kind, locale) se escoge la versión aprobada
        con mayor `version`. Se desactivan/des-aprueban todas las versiones
        de esa combinación lógica y se marca como activa+aprobada la elegida.
        """
        # 1. Filtrar candidatos aprobados para empresa+agent(+locale)
        query = db.query(self.model).filter(
            self.model.empresa_id == empresa_id,
            self.model.is_approved == True,  # noqa: E712
        )

        # if pattern is not None:
        #     query = query.filter(self.model.pattern == pattern)

        # if procedimiento is not None:
        #     proc = (procedimiento or "").strip()
        #     if proc:
        #         query = query.filter(
        #             func.lower(self.model.procedimiento).like(f"%{proc.lower()}%")
        #         )

        # if agent is None or agent == "":
        #     query = query.filter(self.model.agent.is_(None))
        # else:
        #     query = query.filter(self.model.agent == agent)

        # if locale is None or locale == "":
        #     query = query.filter(self.model.locale.is_(None))
        # else:
        #     query = query.filter(self.model.locale == locale)

        approved_blocks: List[PromptBlock] = query.all()
        if not approved_blocks:
            return []

        # 2. Agrupar por (kind, agent, locale, pattern, procedimiento) y elegir la versión aprobada más alta
        latest_by_family: dict[tuple[str, Optional[str], Optional[str], str, str], PromptBlock] = {}
        for pb in approved_blocks:
            key = (pb.kind, pb.agent, pb.locale, pb.pattern, pb.procedimiento)
            current = latest_by_family.get(key)
            if current is None or pb.version > current.version:
                latest_by_family[key] = pb

        latest_blocks = list(latest_by_family.values())
        
        # 3. Para cada familia, activar la versión elegida y desactivar+des-aprobar el resto
        for pb in latest_blocks:
            self._activate_instance(db, prompt_block=pb, commit=False)

        db.commit()

        for pb in latest_blocks:
            db.refresh(pb)

        nestor_id = SettingsFromDB.get_nestor_empresa_id(db)
        if empresa_id == nestor_id:
            CacheCentral.clear_like(db,"prompt_blocks:%")
        else:
            self._invalidate_prompt_cache_for_blocks(db, latest_blocks)


        return latest_blocks


crud_prompt_block = PromptBlockCRUD()
