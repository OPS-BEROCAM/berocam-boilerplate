/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
/**
 * Esquema para actualizar parcialmente un contacto.
 * Hereda de `ContactoBase` sin campos adicionales, lo que permite modificar rol, email, teléfono y principal.
 */
export type ContactoUpdate = {
    rol?: (string | null);
    telefono?: (string | null);
    email?: (string | null);
    principal?: boolean;
};

