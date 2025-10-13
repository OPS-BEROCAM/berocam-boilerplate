/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { HelpRequestCreate } from '../models/HelpRequestCreate';
import type { HelpRequestOut } from '../models/HelpRequestOut';
import type { HelpRequestsOut } from '../models/HelpRequestsOut';
import type { HelpRequestUpdate } from '../models/HelpRequestUpdate';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class HelpRequestsService {
    /**
     * List Help Requests
     * Listado único con filtros opcionales.
     *
     * Devuelve:
     * - `data`: lista de `HelpRequestOut`.
     * - `count`: total de filas sin paginar.
     * @param sessionId Filtrar por sesión
     * @param status pending | in_progress | closed
     * @param kind Tipo/categoría
     * @param notClosed Si es True, devuelve solo estados != 'closed'
     * @param orderBy
     * @param orderDir
     * @param limit
     * @param offset
     * @returns HelpRequestsOut Successful Response
     * @throws ApiError
     */
    public static helpRequestsListHelpRequests(
        sessionId?: (string | null),
        status?: (string | null),
        kind?: (string | null),
        notClosed: boolean = false,
        orderBy: string = 'created_at',
        orderDir: string = 'desc',
        limit: number = 100,
        offset?: number,
    ): CancelablePromise<HelpRequestsOut> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/help-requests/',
            query: {
                'session_id': sessionId,
                'status': status,
                'kind': kind,
                'not_closed': notClosed,
                'order_by': orderBy,
                'order_dir': orderDir,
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
     * Create Help Request
     * Crea una `HelpRequest`. `empresa_id` se fuerza desde el contexto actual.
     * @param requestBody
     * @returns HelpRequestOut Successful Response
     * @throws ApiError
     */
    public static helpRequestsCreateHelpRequest(
        requestBody: HelpRequestCreate,
    ): CancelablePromise<HelpRequestOut> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/help-requests/',
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Get Help Request
     * Obtiene una `HelpRequest` por ID validando empresa.
     * @param helpRequestId
     * @returns HelpRequestOut Successful Response
     * @throws ApiError
     */
    public static helpRequestsGetHelpRequest(
        helpRequestId: string,
    ): CancelablePromise<HelpRequestOut> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/help-requests/{help_request_id}',
            path: {
                'help_request_id': helpRequestId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Update Help Request
     * Actualiza una `HelpRequest`. Si en el body llega `status`:
     * - `closed`: aplica cierre (y usa `closed_by_id`/`closed_at` si se pasan).
     * - `pending` o `in_progress`: limpia marcas de cierre.
     * Si no llega `status`, actualiza solo los campos generales.
     * @param helpRequestId
     * @param requestBody
     * @param closedById Quien cierra (opcional, sólo si status='closed')
     * @param closedAt Momento de cierre en UTC (opcional, sólo si status='closed')
     * @returns HelpRequestOut Successful Response
     * @throws ApiError
     */
    public static helpRequestsUpdateHelpRequest(
        helpRequestId: string,
        requestBody: HelpRequestUpdate,
        closedById?: (string | null),
        closedAt?: (string | null),
    ): CancelablePromise<HelpRequestOut> {
        return __request(OpenAPI, {
            method: 'PUT',
            url: '/help-requests/{help_request_id}',
            path: {
                'help_request_id': helpRequestId,
            },
            query: {
                'closed_by_id': closedById,
                'closed_at': closedAt,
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
     * Delete Help Request
     * Elimina una `HelpRequest` por ID validando empresa.
     * @param helpRequestId
     * @returns void
     * @throws ApiError
     */
    public static helpRequestsDeleteHelpRequest(
        helpRequestId: string,
    ): CancelablePromise<void> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/help-requests/{help_request_id}',
            path: {
                'help_request_id': helpRequestId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
