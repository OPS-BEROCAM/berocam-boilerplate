/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
export type AccesoCreate = {
    edificio_id: string;
    direccion_id?: (string | null);
    nombre_completo: string;
    email?: (string | null);
    telefono?: (string | null);
    numero_documento?: (string | null);
    enviar_autorizado?: boolean;
    matricula_vehiculo?: (string | null);
    num_acompanantes?: number;
    fecha_hora_entrada: string;
    fecha_hora_salida: string;
    margen_entrada?: number;
    margen_salida?: number;
};

