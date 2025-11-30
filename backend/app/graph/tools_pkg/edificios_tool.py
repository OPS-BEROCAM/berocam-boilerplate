# app/graph/tools_pkg/edificios_tool.py
from __future__ import annotations

from typing import List

from langchain_core.tools import StructuredTool

from app.models.empresa import Empresa  # solo si aún lo usas en otros sitios
from app.models.edificio import Edificio
from app.schemas.edificio import EdificioCreate
from app import crud

from app.graph.tools_schemas.edificios import (
    ListarEdificiosArgs,
    ListarEdificiosResult,
    EdificioItem,
    CrearEdificioArgs,
    CrearEdificioResult,
)


class EdificiosToolFactory:
    """
    Tools para listar y crear EDIFICIOS desde el chat.
    """

    def __init__(self, ctx):
        """
        ctx puede ser:
          - un objeto con atributos: db, empresa, empresa_id, user
          - o un dict con claves: "db", "empresa", "empresa_id", "user"
        """
        self.ctx = ctx

    def _get_ctx(self, key: str):
        if isinstance(self.ctx, dict):
            return self.ctx[key]
        return getattr(self.ctx, key)

    # ------------ LISTAR EDIFICIOS ------------

    def _listar_edificios_impl(self, **raw_kwargs) -> ListarEdificiosResult:
        args = ListarEdificiosArgs(**raw_kwargs)

        db = self._get_ctx("db")

        # Determinar empresa_id:
        empresa_id = None
        if args.empresa_id:
            empresa_id = args.empresa_id
        else:
            # 1º intentar coger empresa_id del contexto (lo que hace tu runner ahora)
            try:
                empresa_id = self._get_ctx("empresa_id")
            except Exception:
                # 2º fallback al contexto antiguo con objeto Empresa
                try:
                    empresa: Empresa = self._get_ctx("empresa")
                    empresa_id = empresa.id
                except Exception:
                    raise ValueError(
                        "No se pudo determinar 'empresa_id': falta en los args y en el contexto."
                    )

        q = db.query(Edificio).filter(Edificio.empresa_id == empresa_id)

        if args.filtro_nombre:
            pattern = f"%{args.filtro_nombre.strip()}%"
            q = q.filter(Edificio.nombre.ilike(pattern))

        q = q.order_by(Edificio.nombre.asc(), Edificio.id.asc())
        rows = q.all()

        items = [
            EdificioItem(
                id=str(e.id),
                nombre=(e.nombre or "").strip() or str(e.id),
                descripcion=(e.descripcion or None),
            )
            for e in rows
        ]

        return ListarEdificiosResult(edificios=items)

    # ------------ CREAR EDIFICIO ------------

    def _crear_edificio_impl(self, **raw_kwargs) -> CrearEdificioResult:
        args = CrearEdificioArgs(**raw_kwargs)

        db = self._get_ctx("db")

        empresa_id = None
        if args.empresa_id:
            empresa_id = args.empresa_id
        else:
            try:
                empresa_id = self._get_ctx("empresa_id")
            except Exception:
                try:
                    empresa: Empresa = self._get_ctx("empresa")
                    empresa_id = empresa.id
                except Exception:
                    raise ValueError(
                        "No se pudo determinar 'empresa_id' al crear edificio: "
                        "falta en los args y en el contexto."
                    )

        edificio_in = EdificioCreate(
            nombre=args.nombre,
            descripcion=args.descripcion,
        )

        edificio: Edificio = crud.crud_edificio.create(
            db,
            empresa_id=empresa_id,
            obj_in=edificio_in,
        )

        return CrearEdificioResult(
            id=str(edificio.id),
            nombre=(edificio.nombre or "").strip() or str(edificio.id),
            descripcion=(edificio.descripcion or None),
        )

    # ------------ Exposición como StructuredTool ------------

    def build(self) -> List[StructuredTool]:
        tools: List[StructuredTool] = []

        listar_tool = StructuredTool.from_function(
            name="edificios.listar_edificios",
            description=(
                "Devuelve la lista de edificios o instalaciones disponibles para una empresa. "
                "ÚSALA SIEMPRE que el usuario deba seleccionar un edificio o instalación "
                "(por ejemplo, al crear una gestión de acceso). "
                "NO uses 'views.address.address_list' para este propósito. "
                "Muestra siempre al usuario las opciones devueltas y pídele que seleccione una. "
                "El parámetro 'empresa_id' lo gestiona normalmente el sistema; "
                "no pidas nunca al usuario que lo escriba."
            ),
            func=self._listar_edificios_impl,
            args_schema=ListarEdificiosArgs,
            return_schema=ListarEdificiosResult,
            metadata={
                "category": "edificios",
                "domain": "edificios",
                "write": False,
                "is_visible": True,
                "tags": ["edificios", "listado"],
                "level": 0,
            },
        )
        tools.append(listar_tool)

        crear_tool = StructuredTool.from_function(
            name="edificios.crear_edificio",
            description=(
                "Crea un nuevo edificio / instalación para una empresa. "
                "Úsalo solo cuando el usuario indique claramente que quiere dar de alta "
                "un edificio nuevo porque ninguno de los existentes le sirve. "
                "El parámetro 'empresa_id' lo gestiona normalmente el sistema; "
                "no pidas nunca al usuario que lo escriba."
            ),
            func=self._crear_edificio_impl,
            args_schema=CrearEdificioArgs,
            return_schema=CrearEdificioResult,
            metadata={
                "category": "edificios",
                "domain": "edificios",
                "write": True,
                "confirmation": "Runtime",
                "is_visible": True,
                "tags": ["edificios"],
                "level": 1,
                "final_flags":""

            },
        )
        tools.append(crear_tool)

        return tools


#def build_tools(ctx) -> List[StructuredTool]:
#    return EdificiosToolFactory(ctx).build()
