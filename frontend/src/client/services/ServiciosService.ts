/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { ServicioCreate } from '../models/ServicioCreate';
import type { ServicioOut } from '../models/ServicioOut';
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
}
