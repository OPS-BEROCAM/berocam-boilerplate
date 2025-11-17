/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
/**
 * Datos para crear/actualizar una línea de cuota.
 * No lleva id ni orden, eso lo gestiona el backend.
 */
export type CuotaLineaCreate = {
    concepto: string;
    descripcion?: (string | null);
    importe?: number;
};

