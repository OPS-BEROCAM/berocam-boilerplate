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
    kind: PromptBlockOut.kind;
    /**
     * Ej. 'es-DO', 'es' o None
     */
    locale?: (string | null);
    /**
     * Versionado manual (>=1)
     */
    version?: number;
    /**
     * Soft enable/disable para lookup
     */
    is_active?: boolean;
    /**
     * Texto del bloque o JSON (tools_catalog)
     */
    content: string;
    version_comment?: (string | null);
    version_name?: (string | null);
    id: string;
    created_at: string;
    updated_at: string;
};
export namespace PromptBlockOut {
    export enum kind {
        SYSTEM_CORE = 'system_core',
        STYLE = 'style',
        TACTICAL = 'tactical',
        SERVICE_CATALOG = 'service_catalog',
        TOOLS_CATALOG = 'tools_catalog',
        SYSTEM_EXTRA = 'system_extra',
    }
}

