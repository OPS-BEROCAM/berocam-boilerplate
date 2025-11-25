from datetime import datetime
from uuid import UUID
from pydantic import BaseModel


class EmpresaFunctionBase(BaseModel):
    empresa_id: UUID
    function_id: UUID
    is_enabled: bool = True


class EmpresaFunctionCreate(EmpresaFunctionBase):
    pass


class EmpresaFunctionOut(EmpresaFunctionBase):
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
