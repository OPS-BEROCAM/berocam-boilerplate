/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
/**
 * Payload para actualizar un bloque (parcial).
 * - No permitimos cambiar 'kind' por seguridad de dominio (si lo necesitas, crea otro bloque).
 * - locale: "" => None
 */
export type PromptBlockUpdate = {
    locale?: (string | null);
    is_active?: (boolean | null);
    content?: (string | null);
    version_comment?: (string | null);
    version_name?: (string | null);
};

