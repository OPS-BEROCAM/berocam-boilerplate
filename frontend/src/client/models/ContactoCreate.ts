/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
/**
 * Esquema para la creación de un nuevo contacto.
 */
export type ContactoCreate = {
    rol?: (string | null);
    telefono?: (string | null);
    email?: (string | null);
    principal?: boolean;
    cliente_id: string;
    user_id: string;
};

