/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { TipoFacturacion } from './TipoFacturacion';
export type ServicioOut = {
    nombre: string;
    descripcion?: (string | null);
    restricciones_cobertura?: (string | null);
    condiciones_especiales?: (string | null);
    tipo_facturacion?: (TipoFacturacion | null);
    post_pricing_formula?: (Record<string, any> | null);
    pricing_inconsistencias?: (Record<string, any> | null);
    fecha_inicio?: (string | null);
    fecha_fin?: (string | null);
    activo?: (boolean | null);
    orden?: number;
    id: string;
    empresa_id: string;
};

