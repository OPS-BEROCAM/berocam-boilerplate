/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
/**
 * Esquema de respuesta para la lectura de un contacto.
 * Incluye los identificadores y todos los campos relevantes.
 */
export type ContactoRead = {
    rol?: (string | null);
    telefono?: (string | null);
    email?: (string | null);
    principal?: boolean;
    id: string;
    cliente_id: string;
    user_id: string;
};

