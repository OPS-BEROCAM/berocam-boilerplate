/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
export type ServicioOut = {
    nombre: string;
    descripcion?: (string | null);
    restricciones_cobertura?: (string | null);
    condiciones_especiales?: (string | null);
    fecha_inicio?: (string | null);
    fecha_fin?: (string | null);
    activo?: (boolean | null);
    /**
     * Frecuencia en días
     */
    repetir_cada?: (number | null);
    id: string;
    empresa_id: string;
};

