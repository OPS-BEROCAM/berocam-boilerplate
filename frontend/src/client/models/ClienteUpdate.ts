/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { TipoCliente } from './TipoCliente';
export type ClienteUpdate = {
    id: string;
    tipo_documento?: (string | null);
    numero_documento?: (string | null);
    nacionalidad?: (string | null);
    tipo_cliente?: (TipoCliente | null);
    nombre?: (string | null);
    apellido_1?: (string | null);
    apellido_2?: (string | null);
    sexo?: (string | null);
    fecha_nacimiento?: (string | null);
    telefono?: (string | null);
    email?: (string | null);
    fecha_alta: string;
    empresa_id: string;
    fecha_baja?: (string | null);
    factura_oficial?: (boolean | null);
    is_principal?: (boolean | null);
};

