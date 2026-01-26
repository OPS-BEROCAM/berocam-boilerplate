/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
/**
 * Respuesta/DTO de un bloque almacenado.
 */
export type PromptBlockOut = {
    /**
     * NULL = bloque base genérico
     */
    empresa_id?: (string | null);
    /**
     * Tipo de bloque de prompt
     */
    kind: PromptBlockOut.kind;
    /**
     * Identificador lógico del agente (orchestrator, knowledge, tools, ...)
     */
    agent?: (string | null);
    /**
     * Identificador del grafo/langraph asociado (patrón de agentes)
     */
    pattern?: string;
    /**
     * Procedimiento/flujo dentro del patrón
     */
    procedimiento?: string;
    /**
     * Ej. 'es-DO', 'es' o None
     */
    locale?: (string | null);
    /**
     * Versionado manual (>=1)
     */
    version?: number;
    /**
     * Marca si la versión está aprobada y lista para ser activada
     */
    is_approved?: boolean;
    /**
     * Soft enable/disable para lookup
     */
    is_active?: boolean;
    /**
     * Orden relativo dentro del prompt del agente
     */
    order_index?: number;
    /**
     * Texto del bloque o JSON (ej. tools_catalog)
     */
    content: string;
    version_comment?: (string | null);
    version_name?: (string | null);
    id: string;
    created_at: string;
    updated_at: string;
};
export namespace PromptBlockOut {
    /**
     * Tipo de bloque de prompt
     */
    export enum kind {
        SYSTEM_CORE = 'system_core',
        STYLE = 'style',
        TACTICAL = 'tactical',
        SERVICE_CATALOG = 'service_catalog',
        TOOLS_CATALOG = 'tools_catalog',
        RENDERING = 'rendering',
        SYSTEM_EXTRA = 'system_extra',
    }
}

