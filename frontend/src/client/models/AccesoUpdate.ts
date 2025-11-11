/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { EstadoAcceso } from './EstadoAcceso';
export type AccesoUpdate = {
    edificio_id?: (string | null);
    direccion_id?: (string | null);
    nombre_completo?: (string | null);
    email?: (string | null);
    telefono?: (string | null);
    numero_documento?: (string | null);
    enviar_autorizado?: (boolean | null);
    matricula_vehiculo?: (string | null);
    num_acompanantes?: (number | null);
    fecha_hora_entrada?: (string | null);
    fecha_hora_salida?: (string | null);
    margen_entrada?: (number | null);
    margen_salida?: (number | null);
    estado?: (EstadoAcceso | null);
    managed_by?: (string | null);
};

