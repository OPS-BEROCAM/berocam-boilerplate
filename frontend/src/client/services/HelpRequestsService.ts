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
     * - `user_q`: busca en usuario (email, nombre, apellidos) **o** en `usuarios_canal.canal_id`.
     * - `status_in` / `kind_in`: listas de filtros; si no se pasan, no filtran.
     * - `not_closed`: si es True y no se pasó `status_in`, excluye `closed`.
     * - `date_from` / `date_to`: rango sobre `created_at` (incluyente).
     * @param sessionId Filtrar por sesión
     * @param userQ Busca en usuario (email, nombre, apellidos) o canal_id asociado
     * @param canalId Coincidencia exacta con usuarios_canal.canal_id
     * @param statusIn Lista de estados: pending|in_progress|closed
     * @param kindIn Lista de tipos: user_request|bot_issue|notification
     * @param notClosed Si True y no hay status_in, excluye 'closed'
     * @param dateFrom YYYY-MM-DD (created_at >=)
     * @param dateTo YYYY-MM-DD (created_at <=)
     * @param orderBy
     * @param orderDir
     * @param limit
     * @param offset
     * @returns HelpRequestsOut Successful Response
     * @throws ApiError
     */
    public static helpRequestsListHelpRequests(
        sessionId?: (string | null),
        userQ?: (string | null),
        canalId?: (string | null),
        statusIn?: (Array<'pending' | 'in_progress' | 'closed'> | null),
        kindIn?: (Array<'user_request' | 'bot_issue' | 'notification'> | null),
        notClosed: boolean = false,
        dateFrom?: (string | null),
        dateTo?: (string | null),
        orderBy: 'created_at' | 'updated_at' = 'created_at',
        orderDir: 'asc' | 'desc' = 'desc',
        limit: number = 100,
        offset?: number,
    ): CancelablePromise<HelpRequestsOut> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/help-requests/',
            query: {
                'session_id': sessionId,
                'user_q': userQ,
                'canal_id': canalId,
                'status_in': statusIn,
                'kind_in': kindIn,
                'not_closed': notClosed,
                'date_from': dateFrom,
                'date_to': dateTo,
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
     * List Help Requests2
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
    public static helpRequestsListHelpRequests2(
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
            url: '/help-requests/l2',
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
