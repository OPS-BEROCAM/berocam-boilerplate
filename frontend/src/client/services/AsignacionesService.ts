/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { QRVerificationRequest } from '../models/QRVerificationRequest';
import type { QRVerificationResponse } from '../models/QRVerificationResponse';
import type { ServicioAsignadoCreate } from '../models/ServicioAsignadoCreate';
import type { ServicioAsignadoEstadoConfirmacionUpdate } from '../models/ServicioAsignadoEstadoConfirmacionUpdate';
import type { ServicioAsignadoRead } from '../models/ServicioAsignadoRead';
import type { ServicioAsignadoUpdate } from '../models/ServicioAsignadoUpdate';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class AsignacionesService {
    /**
     * Listar Asignaciones
     * @returns ServicioAsignadoRead Successful Response
     * @throws ApiError
     */
    public static asignacionesListarAsignaciones(): CancelablePromise<Array<ServicioAsignadoRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/asignaciones/',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Crear Asignacion
     * @param requestBody
     * @param forzar
     * @returns ServicioAsignadoRead Successful Response
     * @throws ApiError
     */
    public static asignacionesCrearAsignacion(
        requestBody: ServicioAsignadoCreate,
        forzar: boolean = false,
    ): CancelablePromise<ServicioAsignadoRead> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/asignaciones/',
            query: {
                'forzar': forzar,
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
     * Listar asignaciones de una orden
     * Devuelve las asignaciones asociadas a una orden concreta.
     * Se filtra por empresa para evitar fugas cross-tenant.
     * @param ordenId
     * @returns ServicioAsignadoRead Successful Response
     * @throws ApiError
     */
    public static asignacionesListarPorOrden(
        ordenId: string,
    ): CancelablePromise<Array<ServicioAsignadoRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/asignaciones/orden/{orden_id}',
            path: {
                'orden_id': ordenId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Obtener Asignacion
     * @param asignacionId
     * @returns ServicioAsignadoRead Successful Response
     * @throws ApiError
     */
    public static asignacionesObtenerAsignacion(
        asignacionId: string,
    ): CancelablePromise<ServicioAsignadoRead> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/asignaciones/{asignacion_id}',
            path: {
                'asignacion_id': asignacionId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Actualizar Asignacion
     * @param asignacionId
     * @param requestBody
     * @param forzar
     * @returns ServicioAsignadoRead Successful Response
     * @throws ApiError
     */
    public static asignacionesActualizarAsignacion(
        asignacionId: string,
        requestBody: ServicioAsignadoUpdate,
        forzar: boolean = false,
    ): CancelablePromise<ServicioAsignadoRead> {
        return __request(OpenAPI, {
            method: 'PUT',
            url: '/asignaciones/{asignacion_id}',
            path: {
                'asignacion_id': asignacionId,
            },
            query: {
                'forzar': forzar,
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
     * Eliminar Asignacion
     * @param asignacionId
     * @returns any Successful Response
     * @throws ApiError
     */
    public static asignacionesEliminarAsignacion(
        asignacionId: string,
    ): CancelablePromise<any> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/asignaciones/{asignacion_id}',
            path: {
                'asignacion_id': asignacionId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Actualizar Estado Confirmacion Asignacion
     * @param asignacionId
     * @param requestBody
     * @returns ServicioAsignadoRead Successful Response
     * @throws ApiError
     */
    public static asignacionesActualizarEstadoConfirmacionAsignacion(
        asignacionId: string,
        requestBody: ServicioAsignadoEstadoConfirmacionUpdate,
    ): CancelablePromise<ServicioAsignadoRead> {
        return __request(OpenAPI, {
            method: 'PATCH',
            url: '/asignaciones/{asignacion_id}/confirmacion',
            path: {
                'asignacion_id': asignacionId,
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
     * Verificar Qr Acceso
     * @param asignacionId
     * @param requestBody
     * @returns QRVerificationResponse Successful Response
     * @throws ApiError
     */
    public static asignacionesVerificarQrAcceso(
        asignacionId: string,
        requestBody: QRVerificationRequest,
    ): CancelablePromise<QRVerificationResponse> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/asignaciones/{asignacion_id}/qr-acceso',
            path: {
                'asignacion_id': asignacionId,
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
