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
     * Devuelve la configuración de patrones, agentes y bloques
     * @returns any Successful Response
     * @throws ApiError
     */
    public static promptBlocksGetPatternConfiguration(): CancelablePromise<any> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/prompt-blocks/config/patterns',
            errors: {
                404: `Not found`,
            },
        });
    }
    /**
     * List Prompt Blocks
     * Lista prompt_blocks usando el filtro PromptBlockQuery.
     * @param empresaId
     * @param kind
     * @param agent
     * @param pattern
     * @param procedimiento
     * @param locale
     * @param contentQuery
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
        procedimiento?: (string | null),
        locale?: (string | null),
        contentQuery?: (string | null),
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
                'procedimiento': procedimiento,
                'locale': locale,
                'content_query': contentQuery,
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
     * Crea un nuevo PromptBlock aplicando la empresa del usuario si no viene en payload.
     * @param requestBody
     * @param deactivatePrevious Si el nuevo bloque está activo, desactiva anteriores del mismo (empresa_id, pattern, agent, kind)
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
     * Lista PromptBlocks de Nestor (helper backend, empresa fija)
     * Igual que list_prompt_blocks pero fijando empresa_id=Nestor
     * sin exponer el UUID a la cuenta/usuario.
     * @param kind
     * @param agent
     * @param pattern
     * @param procedimiento
     * @param locale
     * @param contentQuery
     * @param isActive
     * @param isApproved
     * @param limit
     * @param offset
     * @returns PromptBlockOut Successful Response
     * @throws ApiError
     */
    public static promptBlocksListNestorPromptBlocks(
        kind?: (string | null),
        agent?: (string | null),
        pattern?: (string | null),
        procedimiento?: (string | null),
        locale?: (string | null),
        contentQuery?: (string | null),
        isActive?: (boolean | null),
        isApproved?: (boolean | null),
        limit: number = 100,
        offset?: number,
    ): CancelablePromise<Array<PromptBlockOut>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/prompt-blocks/nestor',
            query: {
                'kind': kind,
                'agent': agent,
                'pattern': pattern,
                'procedimiento': procedimiento,
                'locale': locale,
                'content_query': contentQuery,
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
     * Crea PromptBlock en empresa Nestor (empresa fija)
     * @param requestBody
     * @param deactivatePrevious Si el nuevo bloque está activo, desactiva anteriores del mismo (pattern, agent, kind, locale) en Nestor
     * @returns PromptBlockOut Successful Response
     * @throws ApiError
     */
    public static promptBlocksCreateNestorPromptBlock(
        requestBody: PromptBlockCreate,
        deactivatePrevious: boolean = true,
    ): CancelablePromise<PromptBlockOut> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/prompt-blocks/nestor',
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
     * Devuelve el total de prompt_blocks que cumplen el filtro.
     * @param empresaId
     * @param kind
     * @param agent
     * @param pattern
     * @param procedimiento
     * @param locale
     * @param contentQuery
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
        procedimiento?: (string | null),
        locale?: (string | null),
        contentQuery?: (string | null),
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
                'procedimiento': procedimiento,
                'locale': locale,
                'content_query': contentQuery,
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
     * Lista todas las versiones para empresa+pattern+agent+kind
     * @param empresaId
     * @param kind
     * @param agent
     * @param pattern
     * @param procedimiento
     * @param locale
     * @returns PromptBlockOut Successful Response
     * @throws ApiError
     */
    public static promptBlocksListPromptBlockVersions(
        empresaId: string,
        kind: string,
        agent?: (string | null),
        pattern?: (string | null),
        procedimiento?: (string | null),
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
                'procedimiento': procedimiento,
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
     * Create New Version From Prompt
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
     * Activate Prompt Version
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
     * Activate Approved Prompt Versions
     * @param empresaId Empresa a usar. Si se omite, se toma la del usuario autenticado.
     * @param agent
     * @param pattern
     * @param procedimiento
     * @param locale
     * @returns PromptBlockOut Successful Response
     * @throws ApiError
     */
    public static promptBlocksActivateApprovedPromptVersions(
        empresaId?: (string | null),
        agent?: (string | null),
        pattern?: (string | null),
        procedimiento?: (string | null),
        locale?: (string | null),
    ): CancelablePromise<Array<PromptBlockOut>> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/prompt-blocks/activate-approved',
            query: {
                'empresa_id': empresaId,
                'agent': agent,
                'pattern': pattern,
                'procedimiento': procedimiento,
                'locale': locale,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Activa en bloque las versiones aprobadas de Nestor (empresa fija)
     * @param agent
     * @param pattern
     * @param procedimiento
     * @param locale
     * @returns PromptBlockOut Successful Response
     * @throws ApiError
     */
    public static promptBlocksActivateApprovedPromptVersionsNestor(
        agent?: (string | null),
        pattern?: (string | null),
        procedimiento?: (string | null),
        locale?: (string | null),
    ): CancelablePromise<Array<PromptBlockOut>> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/prompt-blocks/nestor/activate-approved',
            query: {
                'agent': agent,
                'pattern': pattern,
                'procedimiento': procedimiento,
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
