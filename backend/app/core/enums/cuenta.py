from enum import Enum

class TipoCuenta(str, Enum):
    persona = "persona"
    empresa = "empresa"