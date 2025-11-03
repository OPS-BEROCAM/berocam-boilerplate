/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { PromptBlockCreate } from '../models/PromptBlockCreate';
import type { PromptBlockOut } from '../models/PromptBlockOut';
import type { PromptBlockUpdate } from '../models/PromptBlockUpdate';
import type { PromptLookupRequest } from '../models/PromptLookupRequest';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class PromptBlocksService {
    /**
     * List Prompt Blocks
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
