/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { OpcionServicioRead } from './OpcionServicioRead';
export type DetalleOrdenServicioRead = {
    servicio_id: string;
    descripcion?: (string | null);
    cantidad?: number;
    id: string;
    orden_id: string;
    empresa_id: string;
    precio_unitario: number;
    total: number;
    opcion_servicio_id?: (string | null);
    opcion_servicio?: (OpcionServicioRead | null);
};

