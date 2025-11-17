/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { PromptBlockCreate } from '../models/PromptBlockCreate';
import type { PromptBlockNewVersionRequest } from '../models/PromptBlockNewVersionRequest';
import type { PromptBlockOut } from '../models/PromptBlockOut';
import type { PromptBlockUpdate } from '../models/PromptBlockUpdate';
import type { PromptLookupRequest } from '../models/PromptLookupRequest';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class PromptBlocksService {
    /**
     * List Prompt Blocks
     * Lista prompt_blocks con filtros opcionales.
     *
     * Esta ruta es de lectura; no aplica restricciones de edición.
     * (Si quieres endurecerla, se puede usar ensure_can_edit_empresa aquí
     * filtrando por empresa_id y current_user).
     * @param empresaId
     * @param kind PBKind
     * @param locale
     * @param isActive
     * @param limit
     * @param offset
     * @returns PromptBlockOut Successful Response
     * @throws ApiError
     */
    public static promptBlocksListPromptBlocks(
        empresaId?: (string | null),
        kind?: (string | null),
        locale?: (string | null),
        isActive?: (boolean | null),
        limit: number = 100,
        offset?: number,
    ): CancelablePromise<Array<PromptBlockOut>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/prompt-blocks/',
            query: {
                'empresa_id': empresaId,
                'kind': kind,
                'locale': locale,
                'is_active': isActive,
                'limit': limit,
                'offset': offset,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Create Prompt Block
     * Crea un nuevo prompt_block.
     *
     * Si `deactivate_previous=True` y el nuevo bloque se marca como activo,
     * desactiva las versiones previas de la misma combinación (empresa_id, kind, locale).
     * @param requestBody
     * @param deactivatePrevious Si el nuevo bloque está activo, desactiva anteriores del mismo (empresa_id, kind, locale)
     * @returns PromptBlockOut Successful Response
     * @throws ApiError
     */
    public static promptBlocksCreatePromptBlock(
        requestBody: PromptBlockCreate,
        deactivatePrevious: boolean = true,
    ): CancelablePromise<PromptBlockOut> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/prompt-blocks/',
            query: {
                'deactivate_previous': deactivatePrevious,
            },
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Count Prompt Blocks
     * Devuelve el número total de prompt_blocks que cumplen el filtro.
     * @param empresaId
     * @param kind PBKind
     * @param locale
     * @param isActive
     * @returns number Successful Response
     * @throws ApiError
     */
    public static promptBlocksCountPromptBlocks(
        empresaId?: (string | null),
        kind?: (string | null),
        locale?: (string | null),
        isActive?: (boolean | null),
    ): CancelablePromise<number> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/prompt-blocks/count',
            query: {
                'empresa_id': empresaId,
                'kind': kind,
                'locale': locale,
                'is_active': isActive,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Get Prompt Block
     * Obtiene un prompt_block por id.
     * @param id
     * @returns PromptBlockOut Successful Response
     * @throws ApiError
     */
    public static promptBlocksGetPromptBlock(
        id: string,
    ): CancelablePromise<PromptBlockOut> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/prompt-blocks/{id}',
            path: {
                'id': id,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Update Prompt Block
     * Actualiza un prompt_block existente (sin crear nueva versión).
     *
     * Para cambios de comportamiento, se recomienda usar la ruta de nueva versión
     * `/{id}/new-version` para mantener histórico.
     * @param id
     * @param requestBody
     * @returns PromptBlockOut Successful Response
     * @throws ApiError
     */
    public static promptBlocksUpdatePromptBlock(
        id: string,
        requestBody: PromptBlockUpdate,
    ): CancelablePromise<PromptBlockOut> {
        return __request(OpenAPI, {
            method: 'PATCH',
            url: '/prompt-blocks/{id}',
            path: {
                'id': id,
            },
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Delete Prompt Block
     * Elimina un prompt_block.
     * @param id
     * @returns void
     * @throws ApiError
     */
    public static promptBlocksDeletePromptBlock(
        id: string,
    ): CancelablePromise<void> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/prompt-blocks/{id}',
            path: {
                'id': id,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Lista todas las versiones para empresa+kind+locale
     * Devuelve todas las versiones (activas y desactivadas) para la combinación
     * (empresa_id, kind, locale), ordenadas de más reciente a más antigua.
     *
     * Esta ruta está pensada para la pantalla de historial de versiones.
     * @param empresaId
     * @param kind PBKind
     * @param locale
     * @returns PromptBlockOut Successful Response
     * @throws ApiError
     */
    public static promptBlocksListPromptBlockVersions(
        empresaId: string,
        kind: string,
        locale: string,
    ): CancelablePromise<Array<PromptBlockOut>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/prompt-blocks/versions',
            query: {
                'empresa_id': empresaId,
                'kind': kind,
                'locale': locale,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Crea una nueva versión a partir de un prompt existente
     * Crea una nueva versión para la misma combinación (empresa_id, kind, locale)
     * tomando como base el prompt con id = id.
     *
     * - La nueva versión siempre empieza desactivada.
     * - Si `payload.activate=True`, se activa y se desactivan las demás versiones
     * de esa combinación.
     * @param id
     * @param requestBody
     * @returns PromptBlockOut Successful Response
     * @throws ApiError
     */
    public static promptBlocksCreateNewVersionFromPrompt(
        id: string,
        requestBody: PromptBlockNewVersionRequest,
    ): CancelablePromise<PromptBlockOut> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/prompt-blocks/{id}/new-version',
            path: {
                'id': id,
            },
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Activa una versión concreta y desactiva el resto de esa combinación
     * Activa la versión identificada por id y desactiva el resto de versiones
     * (misma empresa_id, kind, locale).
     * @param id
     * @returns PromptBlockOut Successful Response
     * @throws ApiError
     */
    public static promptBlocksActivatePromptVersion(
        id: string,
    ): CancelablePromise<PromptBlockOut> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/prompt-blocks/{id}/activate',
            path: {
                'id': id,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Lookup Prompt Blocks
     * Punto de entrada para el ensamblado de prompts (lookup por slots/kind),
     * delegando en el servicio `build_lookup`.
     * @param requestBody
     * @returns any Successful Response
     * @throws ApiError
     */
    public static promptBlocksLookupPromptBlocks(
        requestBody: PromptLookupRequest,
    ): CancelablePromise<any> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/prompt-blocks/lookup',
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
