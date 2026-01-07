/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { EstadoConfirmacion } from './EstadoConfirmacion';
import type { EstadoValidacion } from './EstadoValidacion';
export type ServicioAsignadoCreate = {
    zona_id: string;
    tipo_servicio_id: string;
    opcion_servicio_id?: (string | null);
    fecha: string;
    hora_inicio: string;
    start_utc?: (string | null);
    duracion_total: number;
    estado_validacion: EstadoValidacion;
    estado_confirmacion: EstadoConfirmacion;
    orden_id?: (string | null);
};

