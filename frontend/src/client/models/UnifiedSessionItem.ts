/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
/**
 * Elemento de la lista unificada de sesiones para monitorización y búsqueda.
 *
 * Los campos temporales se entregan en hora local de la empresa, con offset
 * explícito en formato ISO 8601. La conversión de UTC a hora local se realiza
 * en el servicio de negocio.
 */
export type UnifiedSessionItem = {
    sesion_id: string;
    user_id?: (string | null);
    user_full_name?: (string | null);
    canal?: (string | null);
    canal_id?: (string | null);
    created_at_iso?: (string | null);
    last_activity_iso?: (string | null);
};

