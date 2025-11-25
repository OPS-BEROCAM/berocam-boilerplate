/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { LlmFunctionCreate } from '../models/LlmFunctionCreate';
import type { LlmFunctionOut } from '../models/LlmFunctionOut';
import type { LlmFunctionUpdate } from '../models/LlmFunctionUpdate';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class LlmFunctionsService {
    /**
     * List Llm Functions
     * Lista el catálogo global de funciones (llm_function) con filtros básicos.
     *
     * Solo accesible para plataforma (no atado a una empresa concreta).
     * @param search Búsqueda textual por code/name/description
     * @param category Filtra por categoría de función
     * @param isActive Filtra por funciones activas/inactivas
     * @param limit
     * @param offset
     * @returns LlmFunctionOut Successful Response
     * @throws ApiError
     */
    public static llmFunctionsListLlmFunctions(
        search?: (string | null),
        category?: (string | null),
        isActive?: (boolean | null),
        limit: number = 100,
        offset?: number,
    ): CancelablePromise<Array<LlmFunctionOut>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/llm-functions/',
            query: {
                'search': search,
                'category': category,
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
     * Create Llm Function
     * Crea una nueva función global.
     *
     * - `code` debe ser único (ej. 'calendar', 'orders').
     * - `name`, `description`, `category` describen la función a nivel negocio.
     * @param requestBody
     * @returns LlmFunctionOut Successful Response
     * @throws ApiError
     */
    public static llmFunctionsCreateLlmFunction(
        requestBody: LlmFunctionCreate,
    ): CancelablePromise<LlmFunctionOut> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/llm-functions/',
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Get Llm Function
     * Devuelve una función por id.
     * @param id
     * @returns LlmFunctionOut Successful Response
     * @throws ApiError
     */
    public static llmFunctionsGetLlmFunction(
        id: string,
    ): CancelablePromise<LlmFunctionOut> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/llm-functions/{id}',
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
     * Update Llm Function
     * Actualiza una función existente (nombre, descripción, categoría, is_active).
     * No permite cambiar el `code` desde esta ruta.
     * @param id
     * @param requestBody
     * @returns LlmFunctionOut Successful Response
     * @throws ApiError
     */
    public static llmFunctionsUpdateLlmFunction(
        id: string,
        requestBody: LlmFunctionUpdate,
    ): CancelablePromise<LlmFunctionOut> {
        return __request(OpenAPI, {
            method: 'PATCH',
            url: '/llm-functions/{id}',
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
     * Delete Llm Function
     * Elimina una función del catálogo global.
     *
     * Ten en cuenta:
     * - Si hay relaciones en empresa_function, con ON DELETE CASCADE se eliminarán.
     * - Alternativamente puedes usar `is_active=False` en lugar de borrar.
     * @param id
     * @returns void
     * @throws ApiError
     */
    public static llmFunctionsDeleteLlmFunction(
        id: string,
    ): CancelablePromise<void> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/llm-functions/{id}',
            path: {
                'id': id,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
