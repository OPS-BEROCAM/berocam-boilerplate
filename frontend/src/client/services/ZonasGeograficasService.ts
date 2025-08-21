/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { ZonaGeograficaCreate } from '../models/ZonaGeograficaCreate';
import type { ZonaGeograficaRead } from '../models/ZonaGeograficaRead';
import type { ZonaGeograficaUpdate } from '../models/ZonaGeograficaUpdate';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class ZonasGeograficasService {
    /**
     * Listar Zonas
     * @returns ZonaGeograficaRead Successful Response
     * @throws ApiError
     */
    public static zonasGeograficasListarZonas(): CancelablePromise<Array<ZonaGeograficaRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/zonas-geograficas/',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Crear Zona
     * @param requestBody
     * @returns ZonaGeograficaRead Successful Response
     * @throws ApiError
     */
    public static zonasGeograficasCrearZona(
        requestBody: ZonaGeograficaCreate,
    ): CancelablePromise<ZonaGeograficaRead> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/zonas-geograficas/',
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Obtener Zona
     * @param zonaId
     * @returns ZonaGeograficaRead Successful Response
     * @throws ApiError
     */
    public static zonasGeograficasObtenerZona(
        zonaId: string,
    ): CancelablePromise<ZonaGeograficaRead> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/zonas-geograficas/{zona_id}',
            path: {
                'zona_id': zonaId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Actualizar Zona
     * @param zonaId
     * @param requestBody
     * @returns ZonaGeograficaRead Successful Response
     * @throws ApiError
     */
    public static zonasGeograficasActualizarZona(
        zonaId: string,
        requestBody: ZonaGeograficaUpdate,
    ): CancelablePromise<ZonaGeograficaRead> {
        return __request(OpenAPI, {
            method: 'PUT',
            url: '/zonas-geograficas/{zona_id}',
            path: {
                'zona_id': zonaId,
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
     * Eliminar Zona
     * @param zonaId
     * @returns any Successful Response
     * @throws ApiError
     */
    public static zonasGeograficasEliminarZona(
        zonaId: string,
    ): CancelablePromise<any> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/zonas-geograficas/{zona_id}',
            path: {
                'zona_id': zonaId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
