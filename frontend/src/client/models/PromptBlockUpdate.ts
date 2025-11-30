/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
/**
 * Payload para actualizar un bloque (parcial).
 *
 * - No permitimos cambiar 'kind' (si lo necesitas, crea otro bloque).
 * - locale: "" => None
 * - agent no se expone aquí para evitar cambiarlo una vez creado
 * (si necesitas mover un bloque de agente, mejor crear uno nuevo).
 */
export type PromptBlockUpdate = {
    locale?: (string | null);
    is_active?: (boolean | null);
    is_approved?: (boolean | null);
    content?: (string | null);
    version_comment?: (string | null);
    version_name?: (string | null);
    order_index?: (number | null);
    /**
     * Identificador de grafo/langraph asociado
     */
    pattern?: (string | null);
    /**
     * Procedimiento/flujo dentro del patrón
     */
    procedimiento?: (string | null);
};

