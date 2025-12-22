from __future__ import annotations

from typing import Iterable, Set, Optional

from app.schemas.workflow import WorkflowRead
from app.crud import crud_workflow


def _norm_flags(flags: Iterable[str]) -> Set[str]:
    out: Set[str] = set()
    for f in flags or []:
        f2 = (f or "").strip()
        if f2:
            out.add(f2)
    return out


class WorkflowService:
    def __init__(self, crud=crud_workflow) -> None:
        self.crud = crud

    def search_by_state_flags(self, procedure: str, state_flags: list[str]) -> list[WorkflowRead]:
        """
        Devuelve todas las reglas aplicables para (procedure, state_flags):
        rule.flags ⊆ state_flags
        """
        state_set = _norm_flags(state_flags)
        rows = self.crud.list_by_procedure(procedure)

        applicable: list[WorkflowRead] = []
        for r in rows:
            if _norm_flags(r.flags).issubset(state_set):
                applicable.append(r)

        # orden informativo (no es el "winner" final)
        applicable.sort(key=lambda r: (len(r.flags), r.priority), reverse=True)
        return applicable

    def get_next_step(self, procedure: str, state_flags: list[str]) -> Optional[str]:
        """
        get_next_step(procedure, state_flags) -> next_step

        Selección:
        - Reglas aplicables: rule.flags ⊆ state_flags
        - Gana la más específica (más flags requeridas)
        - Desempate por priority (mayor gana)
        - Si no hay aplicables: None
        """
        applicable = self.search_by_state_flags(procedure, state_flags)
        if not applicable:
            return None

        winner = max(
            applicable,
            key=lambda r: (len(r.flags), r.priority),
        )
        return winner.next_step
