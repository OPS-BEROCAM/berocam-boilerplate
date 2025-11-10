# app/crud/crud_cliente.py
from sqlalchemy.orm import Session
from uuid import UUID
from typing import List, Optional
import datetime
from app.models.cliente import Cliente
from app.models.contacto import Contacto
from app.schemas.cliente import ClienteCreate, ClienteUpdate

class CRUDCliente:
    def get(self, db: Session, cliente_id: UUID, empresa_id: UUID) -> Optional[Cliente]:
        return db.query(Cliente).filter(
            Cliente.id == cliente_id,
            Cliente.empresa_id == empresa_id
        ).first()

    def get_all(self, db: Session, empresa_id: UUID) -> List[Cliente]:
        return db.query(Cliente).filter(
            Cliente.empresa_id == empresa_id
        ).all()

 
    
    def get_by_doc(
        self,
        db: Session,
        numero_documento: Optional[str],
        empresa_id,
        tipo_documento: Optional[str] = None,
    ) -> Optional[Cliente]:
        """Devuelve un cliente por número de documento (y opcionalmente tipo),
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

        q = db.query(Cliente).filter(
            Cliente.empresa_id == empresa_id,
            Cliente.numero_documento == nd,
        )
        # Si se pasa tipo_documento no vacío, filtra también por tipo
        if td is not None:
            q = q.filter(Cliente.tipo_documento == td)
        return q.first()

    def create(self, db: Session, cliente_in: ClienteCreate, empresa_id: UUID) -> Cliente:
        data = cliente_in.model_dump(exclude_none=True, exclude_unset=True)
        data.pop("user_id", None)
        cliente = Cliente(**data, empresa_id=empresa_id)
        db.add(cliente)
        db.commit()
        db.refresh(cliente)
        return cliente

    def update(self, db: Session, db_obj: Cliente, cliente_in: ClienteUpdate) -> Cliente:
        for campo, valor in cliente_in.model_dump(exclude_unset=True).items():
            setattr(db_obj, campo, valor)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def remove(self, db: Session, db_obj: Cliente):
        db.delete(db_obj)
        db.commit()
        return db_obj

    def get_by_user_id(self, db: Session, user_id: UUID, empresa_id: UUID) ->List[Cliente]:
        return (
            db.query(Cliente)
            .join(Cliente.contactos)
            .filter(Contacto.user_id == user_id, Cliente.empresa_id == empresa_id)
            .all()
    
        )
    
    def get_principal_by_user_id(self, db: Session, user_id: UUID, empresa_id: UUID) -> Optional[Cliente]:
        return (
            db.query(Cliente)
            .join(Cliente.contactos)
            .filter(Contacto.user_id == user_id, Cliente.empresa_id == empresa_id, Cliente.is_principal==True)
            .first()
    
        )
    
    def dar_de_baja(self, db: Session, cliente: Cliente):
        cliente.fecha_baja = datetime.utcnow()
        db.commit()
        db.refresh(cliente)
        return cliente
        
    def get_multi_by_user_id(
    self, db: Session, user_id: UUID, empresa_id: UUID) -> List[Cliente]:
    # join a contacto y limita por empresa; distinct para evitar duplicados
        return (
            db.query(Cliente)
            .join(Contacto, Contacto.cliente_id == Cliente.id)
            .filter(Contacto.user_id == user_id, Cliente.empresa_id == empresa_id)
            .distinct()
            .all()
    )



crud_cliente = CRUDCliente()
