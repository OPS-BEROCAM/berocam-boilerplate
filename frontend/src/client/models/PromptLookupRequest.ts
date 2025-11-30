/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
/**
 * Request para tu servicio de 'lookup' (empresa->bloques),
 * útil si expones un endpoint de ensamblado por slots.
 */
export type PromptLookupRequest = {
    empresa_id?: (string | null);
    locale?: (string | null);
    /**
     * Grafo/langraph a usar para la construcción del prompt
     */
    pattern?: (string | null);
    /**
     * Agente lógico (orchestrator, knowledge...)
     */
    agent?: (string | null);
    /**
     * Tipo de bloque (system_core, style, tactical, ...)
     */
    kind?: (string | null);
    /**
     * Procedimiento/flujo dentro del patrón
     */
    procedimiento?: (string | null);
    merge_system?: PromptLookupRequest.merge_system;
    merge_style?: PromptLookupRequest.merge_style;
    merge_tactical?: PromptLookupRequest.merge_tactical;
    include_service_catalog?: boolean;
};
export namespace PromptLookupRequest {
    export enum merge_system {
        OVERRIDE = 'override',
        CONCAT = 'concat',
    }
    export enum merge_style {
        OVERRIDE = 'override',
        CONCAT = 'concat',
    }
    export enum merge_tactical {
        OVERRIDE = 'override',
        CONCAT = 'concat',
    }
}

