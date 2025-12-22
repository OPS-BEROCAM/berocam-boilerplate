from __future__ import annotations

from threading import RLock
from typing import Optional

from app.schemas.workflow import WorkflowCreate, WorkflowKey, WorkflowRead, WorkflowUpdate


class WorkflowCrud:
    """
    Repo/CRUD en memoria.
    Clave: (procedure, priority)
    """

    def __init__(self) -> None:
        self._lock = RLock()
        self._store: dict[WorkflowKey, WorkflowRead] = {}

    # ---------- CRUD básico ----------

    def create(self, data: WorkflowCreate) -> WorkflowRead:
        key = WorkflowKey(procedure=data.procedure, priority=data.priority)
        row = WorkflowRead.model_validate(data)

        with self._lock:
            if key in self._store:
                raise ValueError("Ya existe un workflow con esa clave (procedure, priority).")
            self._store[key] = row
        return row

    def upsert(self, data: WorkflowCreate) -> WorkflowRead:
        key = WorkflowKey(procedure=data.procedure, priority=data.priority)
        row = WorkflowRead.model_validate(data)

        with self._lock:
            self._store[key] = row
        return row

    def get(self, procedure: str, priority: int) -> Optional[WorkflowRead]:
        key = WorkflowKey(procedure=procedure, priority=priority)
        with self._lock:
            return self._store.get(key)

    def update(self, procedure: str, priority: int, patch: WorkflowUpdate) -> WorkflowRead:
        key = WorkflowKey(procedure=procedure, priority=priority)

        with self._lock:
            current = self._store.get(key)
            if current is None:
                raise KeyError("No existe ese workflow (procedure, priority).")

            data = current.model_dump()
            patch_data = patch.model_dump(exclude_unset=True)
            data.update(patch_data)

            updated = WorkflowRead.model_validate(data)
            self._store[key] = updated
            return updated

    def delete(self, procedure: str, priority: int) -> bool:
        key = WorkflowKey(procedure=procedure, priority=priority)
        with self._lock:
            return self._store.pop(key, None) is not None

    # ---------- Listados / búsquedas ----------

    def list_all(self) -> list[WorkflowRead]:
        with self._lock:
            return list(self._store.values())

    def list_by_procedure(self, procedure: str) -> list[WorkflowRead]:
        proc = procedure.strip()
        with self._lock:
            rows = [r for k, r in self._store.items() if k.procedure == proc]
        rows.sort(key=lambda r: r.priority)
        return rows

    def list_by_next_step(self, next_step: str) -> list[WorkflowRead]:
        ns = next_step.strip()
        with self._lock:
            return [r for r in self._store.values() if r.next_step == ns]

    def find_by_procedure_and_next_step(self, procedure: str, next_step: str) -> list[WorkflowRead]:
        proc = procedure.strip()
        ns = next_step.strip()
        with self._lock:
            rows = [r for k, r in self._store.items() if k.procedure == proc and r.next_step == ns]
        rows.sort(key=lambda r: r.priority)
        return rows

    def exists(self, procedure: str, priority: int) -> bool:
        return self.get(procedure, priority) is not None


crud_workflow = WorkflowCrud()
