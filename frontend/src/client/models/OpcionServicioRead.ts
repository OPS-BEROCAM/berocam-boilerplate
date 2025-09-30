/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
export type OpcionServicioRead = {
    descripcion: string;
    regla_precio?: (string | null);
    /**
     * Frecuencia en días
     */
    repetir_cada?: (number | null);
    activo?: (boolean | null);
    orden?: number;
    id: string;
    servicio_id: string;
};

