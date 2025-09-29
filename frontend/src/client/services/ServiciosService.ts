/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { OpcionServicioRead } from '../models/OpcionServicioRead';
import type { OpcionServicioUpdate } from '../models/OpcionServicioUpdate';
import type { ServicioCreate } from '../models/ServicioCreate';
import type { ServicioOut } from '../models/ServicioOut';
import type { ServicioUpdate } from '../models/ServicioUpdate';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class ServiciosService {
    /**
     * Listar Servicios
     * @returns ServicioOut Successful Response
     * @throws ApiError
     */
    public static serviciosListarServicios(): CancelablePromise<Array<ServicioOut>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/servicios/',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Crear Servicio
     * @param requestBody
     * @returns ServicioOut Successful Response
     * @throws ApiError
     */
    public static serviciosCrearServicio(
        requestBody: ServicioCreate,
    ): CancelablePromise<ServicioOut> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/servicios/',
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Obtener Servicio
     * @param servicioId
     * @returns ServicioOut Successful Response
     * @throws ApiError
     */
    public static serviciosObtenerServicio(
        servicioId: string,
    ): CancelablePromise<ServicioOut> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/servicios/{servicio_id}',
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
     * Actualizar Servicio
     * @param servicioId
     * @param requestBody
     * @returns ServicioOut Successful Response
     * @throws ApiError
     */
    public static serviciosActualizarServicio(
        servicioId: string,
        requestBody: ServicioUpdate,
    ): CancelablePromise<ServicioOut> {
        return __request(OpenAPI, {
            method: 'PUT',
            url: '/servicios/{servicio_id}',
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
     * Eliminar Servicio
     * @param servicioId
     * @returns any Successful Response
     * @throws ApiError
     */
    public static serviciosEliminarServicio(
        servicioId: string,
    ): CancelablePromise<any> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/servicios/{servicio_id}',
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
     * Listar Opciones De Servicio
     * @param servicioId
     * @returns OpcionServicioRead Successful Response
     * @throws ApiError
     */
    public static serviciosListarOpcionesDeServicio(
        servicioId: string,
    ): CancelablePromise<Array<OpcionServicioRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/servicios/{servicio_id}/opciones',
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
     * Crear Opcion En Servicio
     * @param servicioId
     * @param requestBody
     * @returns OpcionServicioRead Successful Response
     * @throws ApiError
     */
    public static serviciosCrearOpcionEnServicio(
        servicioId: string,
        requestBody: OpcionServicioUpdate,
    ): CancelablePromise<OpcionServicioRead> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/servicios/{servicio_id}/opciones',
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
}
