/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { HelpRequestClose } from '../models/HelpRequestClose';
import type { HelpRequestCreate } from '../models/HelpRequestCreate';
import type { HelpRequestOut } from '../models/HelpRequestOut';
import type { HelpRequestUpdate } from '../models/HelpRequestUpdate';
import type { HelpRequestUpdateStatus } from '../models/HelpRequestUpdateStatus';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class HelpRequestsService {
    /**
     * Listar Help Requests
     * @param status
     * @param kind
     * @param limit
     * @param offset
     * @returns HelpRequestOut Successful Response
     * @throws ApiError
     */
    public static helpRequestsListarHelpRequests(
        status?: (string | null),
        kind?: (string | null),
        limit: number = 100,
        offset?: number,
    ): CancelablePromise<Array<HelpRequestOut>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/help-requests/',
            query: {
                'status_': status,
                'kind': kind,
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
     * Crear Help Request
     * @param requestBody
     * @returns HelpRequestOut Successful Response
     * @throws ApiError
     */
    public static helpRequestsCrearHelpRequest(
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
     * Listar Por Sesion
     * @param sessionId
     * @param limit
     * @param offset
     * @returns HelpRequestOut Successful Response
     * @throws ApiError
     */
    public static helpRequestsListarPorSesion(
        sessionId: string,
        limit: number = 100,
        offset?: number,
    ): CancelablePromise<Array<HelpRequestOut>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/help-requests/session/{session_id}',
            path: {
                'session_id': sessionId,
            },
            query: {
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
     * Listar Pendientes
     * @param limit
     * @returns HelpRequestOut Successful Response
     * @throws ApiError
     */
    public static helpRequestsListarPendientes(
        limit: number = 100,
    ): CancelablePromise<Array<HelpRequestOut>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/help-requests/pending',
            query: {
                'limit': limit,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Obtener Help Request
     * @param helpRequestId
     * @returns HelpRequestOut Successful Response
     * @throws ApiError
     */
    public static helpRequestsObtenerHelpRequest(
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
     * Actualizar Help Request
     * @param helpRequestId
     * @param requestBody
     * @returns HelpRequestOut Successful Response
     * @throws ApiError
     */
    public static helpRequestsActualizarHelpRequest(
        helpRequestId: string,
        requestBody: HelpRequestUpdate,
    ): CancelablePromise<HelpRequestOut> {
        return __request(OpenAPI, {
            method: 'PUT',
            url: '/help-requests/{help_request_id}',
            path: {
                'help_request_id': helpRequestId,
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
     * Eliminar Help Request
     * @param helpRequestId
     * @returns void
     * @throws ApiError
     */
    public static helpRequestsEliminarHelpRequest(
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
    /**
     * Actualizar Estado
     * @param helpRequestId
     * @param requestBody
     * @returns HelpRequestOut Successful Response
     * @throws ApiError
     */
    public static helpRequestsActualizarEstado(
        helpRequestId: string,
        requestBody: HelpRequestUpdateStatus,
    ): CancelablePromise<HelpRequestOut> {
        return __request(OpenAPI, {
            method: 'PATCH',
            url: '/help-requests/{help_request_id}/status',
            path: {
                'help_request_id': helpRequestId,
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
     * Marcar En Progreso
     * @param helpRequestId
     * @param byUserId
     * @returns HelpRequestOut Successful Response
     * @throws ApiError
     */
    public static helpRequestsMarcarEnProgreso(
        helpRequestId: string,
        byUserId?: (string | null),
    ): CancelablePromise<HelpRequestOut> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/help-requests/{help_request_id}/in-progress',
            path: {
                'help_request_id': helpRequestId,
            },
            query: {
                'by_user_id': byUserId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Cerrar Help Request
     * @param helpRequestId
     * @param requestBody
     * @returns HelpRequestOut Successful Response
     * @throws ApiError
     */
    public static helpRequestsCerrarHelpRequest(
        helpRequestId: string,
        requestBody: HelpRequestClose,
    ): CancelablePromise<HelpRequestOut> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/help-requests/{help_request_id}/close',
            path: {
                'help_request_id': helpRequestId,
            },
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
