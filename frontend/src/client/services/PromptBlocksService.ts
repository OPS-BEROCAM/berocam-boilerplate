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
     * Lista prompt_blocks con todos los filtros disponibles:
     * (empresa, kind, agent, locale, is_active, is_approved)
     * @param empresaId
     * @param kind PBKind
     * @param agent
     * @param pattern LangGraph/pattern asociado
     * @param locale
     * @param isActive
     * @param isApproved
     * @param limit
     * @param offset
     * @returns PromptBlockOut Successful Response
     * @throws ApiError
     */
    public static promptBlocksListPromptBlocks(
        empresaId?: (string | null),
        kind?: (string | null),
        agent?: (string | null),
        pattern?: (string | null),
        locale?: (string | null),
        isActive?: (boolean | null),
        isApproved?: (boolean | null),
        limit: number = 100,
        offset?: number,
    ): CancelablePromise<Array<PromptBlockOut>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/prompt-blocks/',
            query: {
                'empresa_id': empresaId,
                'kind': kind,
                'agent': agent,
                'pattern': pattern,
                'locale': locale,
                'is_active': isActive,
                'is_approved': isApproved,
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
     * desactiva las versiones previas de la misma combinación
     * (empresa_id, agent, kind, locale).
     * @param requestBody
     * @param deactivatePrevious Si el nuevo bloque está activo, desactiva anteriores del mismo (empresa_id, agent, kind, locale)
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
     * @param agent Agente lógico (orchestrator, knowledge, tools, ...)
     * @param pattern LangGraph/pattern asociado al bloque
     * @param locale
     * @param isActive
     * @param isApproved
     * @returns number Successful Response
     * @throws ApiError
     */
    public static promptBlocksCountPromptBlocks(
        empresaId?: (string | null),
        kind?: (string | null),
        agent?: (string | null),
        pattern?: (string | null),
        locale?: (string | null),
        isActive?: (boolean | null),
        isApproved?: (boolean | null),
    ): CancelablePromise<number> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/prompt-blocks/count',
            query: {
                'empresa_id': empresaId,
                'kind': kind,
                'agent': agent,
                'pattern': pattern,
                'locale': locale,
                'is_active': isActive,
                'is_approved': isApproved,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Lista todas las versiones para empresa+kind+agent+locale
     * @param empresaId
     * @param kind
     * @param agent
     * @param pattern
     * @param locale
     * @returns PromptBlockOut Successful Response
     * @throws ApiError
     */
    public static promptBlocksListPromptBlockVersions(
        empresaId: string,
        kind: string,
        agent?: (string | null),
        pattern: string = 'default',
        locale?: (string | null),
    ): CancelablePromise<Array<PromptBlockOut>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/prompt-blocks/versions',
            query: {
                'empresa_id': empresaId,
                'kind': kind,
                'agent': agent,
                'pattern': pattern,
                'locale': locale,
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
     * Crea una nueva versión a partir de un prompt existente
     * Crea una nueva versión para la misma combinación (empresa_id, agent, kind, locale)
     * tomando como base el prompt con id = id.
     *
     * - La nueva versión siempre empieza desactivada y sin aprobar.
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
     * (misma empresa_id, agent, kind, locale).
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
     * Activa en bloque las últimas versiones aprobadas por agente
     * Activa en bloque las ÚLTIMAS versiones aprobadas (is_approved = True)
     * para cada (kind, locale) de la combinación (empresa_id, agent, locale).
     *
     * Útil para tu botón “activar todo lo aprobado” por agente.
     * @param empresaId Empresa a usar. Si se omite, se toma la del usuario autenticado.
     * @param agent Agente (orchestrator, knowledge, tools, ...). Si se omite, se asume agent NULL.
     * @param pattern Pattern/langraph (define la topología de agentes).
     * @param locale Locale opcional. Si se omite, se asume locale NULL.
     * @returns PromptBlockOut Successful Response
     * @throws ApiError
     */
    public static promptBlocksActivateApprovedPromptVersions(
        empresaId?: (string | null),
        agent?: (string | null),
        pattern: string = 'default',
        locale?: (string | null),
    ): CancelablePromise<Array<PromptBlockOut>> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/prompt-blocks/activate-approved',
            query: {
                'empresa_id': empresaId,
                'agent': agent,
                'pattern': pattern,
                'locale': locale,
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
