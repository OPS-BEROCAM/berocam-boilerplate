/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { OpcionServicioRead } from '../models/OpcionServicioRead';
import type { OpcionServicioUpdate } from '../models/OpcionServicioUpdate';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class OpcionesServicioService {
    /**
     * Listar Opciones Por Servicio
     * @param servicioId
     * @returns OpcionServicioRead Successful Response
     * @throws ApiError
     */
    public static opcionesServicioListarOpcionesPorServicio(
        servicioId: string,
    ): CancelablePromise<Array<OpcionServicioRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/opciones-servicio/servicios/{servicio_id}/opciones',
            path: {
                'servicio_id': servicioId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Crear Opcion
     * @param servicioId
     * @param requestBody
     * @returns OpcionServicioRead Successful Response
     * @throws ApiError
     */
    public static opcionesServicioCrearOpcion(
        servicioId: string,
        requestBody: OpcionServicioUpdate,
    ): CancelablePromise<OpcionServicioRead> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/opciones-servicio/servicios/{servicio_id}/opciones',
            path: {
                'servicio_id': servicioId,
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
     * Obtener Opcion
     * @param opcionId
     * @returns OpcionServicioRead Successful Response
     * @throws ApiError
     */
    public static opcionesServicioObtenerOpcion(
        opcionId: string,
    ): CancelablePromise<OpcionServicioRead> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/opciones-servicio/{opcion_id}',
            path: {
                'opcion_id': opcionId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Actualizar Opcion
     * @param opcionId
     * @param requestBody
     * @returns OpcionServicioRead Successful Response
     * @throws ApiError
     */
    public static opcionesServicioActualizarOpcion(
        opcionId: string,
        requestBody: OpcionServicioUpdate,
    ): CancelablePromise<OpcionServicioRead> {
        return __request(OpenAPI, {
            method: 'PUT',
            url: '/opciones-servicio/{opcion_id}',
            path: {
                'opcion_id': opcionId,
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
     * Eliminar Opcion
     * @param opcionId
     * @returns any Successful Response
     * @throws ApiError
     */
    public static opcionesServicioEliminarOpcion(
        opcionId: string,
    ): CancelablePromise<any> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/opciones-servicio/{opcion_id}',
            path: {
                'opcion_id': opcionId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
