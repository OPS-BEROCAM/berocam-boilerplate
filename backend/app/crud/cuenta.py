# app/crud/crud_cuenta.py
from sqlalchemy.orm import Session
from uuid import UUID
from typing import List, Optional
import datetime
from app.models.cuenta import Cuenta
from app.models.contacto import Contacto
from app.schemas.cuenta import CuentaCreate, CuentaUpdate

class CRUDCuenta:
    def get(self, db: Session, cuenta_id: UUID, empresa_id: UUID) -> Optional[Cuenta]:
        return db.query(Cuenta).filter(
            Cuenta.id == cuenta_id,
            Cuenta.empresa_id == empresa_id
        ).first()

    def get_all(self, db: Session, empresa_id: UUID) -> List[Cuenta]:
        return db.query(Cuenta).filter(
            Cuenta.empresa_id == empresa_id
        ).all()

 
    
    def get_by_doc(
        self,
        db: Session,
        numero_documento: Optional[str],
        empresa_id,
        tipo_documento: Optional[str] = None,
    ) -> Optional[Cuenta]:
        """Devuelve una cuenta por número de documento (y opcionalmente tipo),
        o None si el número está vacío/nulo."""
        # Normalizar: None / "" / "   " -> None
        def _norm(s: Optional[str]) -> Optional[str]:
            if s is None:
                return None
            s = s.strip()
            return s or None

        nd = _norm(numero_documento)
        td = _norm(tipo_documento)

        # Si no hay número, no buscamos duplicado
        if nd is None:
            return None

        q = db.query(Cuenta).filter(
            Cuenta.empresa_id == empresa_id,
            Cuenta.numero_documento == nd,
        )
        # Si se pasa tipo_documento no vacío, filtra también por tipo
        if td is not None:
            q = q.filter(Cuenta.tipo_documento == td)
        return q.first()

    def create(self, db: Session, cuenta_in: CuentaCreate, empresa_id: UUID) -> Cuenta:
        data = cuenta_in.model_dump(exclude_none=True, exclude_unset=True)
        data.pop("user_id", None)
        cuenta = Cuenta(**data, empresa_id=empresa_id)
        db.add(cuenta)
        db.commit()
        db.refresh(cuenta)
        return cuenta

    def update(self, db: Session, db_obj: Cuenta, cuenta_in: CuentaUpdate) -> Cuenta:
        for campo, valor in cuenta_in.model_dump(exclude_unset=True).items():
            setattr(db_obj, campo, valor)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def remove(self, db: Session, db_obj: Cuenta):
        db.delete(db_obj)
        db.commit()
        return db_obj

    def get_by_user_id(self, db: Session, user_id: UUID, empresa_id: UUID) ->List[Cuenta]:
        return (
            db.query(Cuenta)
            .join(Cuenta.contactos)
            .filter(Contacto.user_id == user_id, Cuenta.empresa_id == empresa_id)
            .all()
    
        )
    
    def get_principal_by_user_id(self, db: Session, user_id: UUID, empresa_id: UUID) -> Optional[Cuenta]:
        return (
            db.query(Cuenta)
            .join(Cuenta.contactos)
            .filter(Contacto.user_id == user_id, Cuenta.empresa_id == empresa_id, Cuenta.is_principal==True)
            .first()
    
        )
    
    def dar_de_baja(self, db: Session, cuenta: Cuenta):
        cuenta.fecha_baja = datetime.utcnow()
        db.commit()
        db.refresh(cuenta)
        return cuenta
        
    def get_multi_by_user_id(
    self, db: Session, user_id: UUID, empresa_id: UUID) -> List[Cuenta]:
    # join a contacto y limita por empresa; distinct para evitar duplicados
        return (
            db.query(Cuenta)
            .join(Contacto, Contacto.cuenta_id == Cuenta.id)
            .filter(Contacto.user_id == user_id, Cuenta.empresa_id == empresa_id)
            .distinct()
            .all()
    )



# Alias de instancia
crud_cuenta = CRUDCuenta()
