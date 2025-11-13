/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { AccesoCreate } from '../models/AccesoCreate';
import type { AccesoRead } from '../models/AccesoRead';
import type { AccesoUpdate } from '../models/AccesoUpdate';
import type { EstadoAcceso } from '../models/EstadoAcceso';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class AccesosService {
    /**
     * Buscar Accesos
     * @param desde
     * @param hasta
     * @param edificioId
     * @param estado
     * @param q
     * @returns AccesoRead Successful Response
     * @throws ApiError
     */
    public static accesosBuscarAccesos(
        desde?: (string | null),
        hasta?: (string | null),
        edificioId?: (string | null),
        estado?: (EstadoAcceso | null),
        q?: (string | null),
    ): CancelablePromise<Array<AccesoRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/accesos/',
            query: {
                'desde': desde,
                'hasta': hasta,
                'edificio_id': edificioId,
                'estado': estado,
                'q': q,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Crear Acceso
     * @param requestBody
     * @returns AccesoRead Successful Response
     * @throws ApiError
     */
    public static accesosCrearAcceso(
        requestBody: AccesoCreate,
    ): CancelablePromise<AccesoRead> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/accesos/',
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Obtener Acceso
     * @param accesoId
     * @returns AccesoRead Successful Response
     * @throws ApiError
     */
    public static accesosObtenerAcceso(
        accesoId: string,
    ): CancelablePromise<AccesoRead> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/accesos/{acceso_id}',
            path: {
                'acceso_id': accesoId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Actualizar Acceso
     * @param accesoId
     * @param requestBody
     * @returns AccesoRead Successful Response
     * @throws ApiError
     */
    public static accesosActualizarAcceso(
        accesoId: string,
        requestBody: AccesoUpdate,
    ): CancelablePromise<AccesoRead> {
        return __request(OpenAPI, {
            method: 'PATCH',
            url: '/accesos/{acceso_id}',
            path: {
                'acceso_id': accesoId,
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
     * Borrar Acceso
     * @param accesoId
     * @returns void
     * @throws ApiError
     */
    public static accesosBorrarAcceso(
        accesoId: string,
    ): CancelablePromise<void> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/accesos/{acceso_id}',
            path: {
                'acceso_id': accesoId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Cancelar Acceso
     * @param accesoId
     * @returns AccesoRead Successful Response
     * @throws ApiError
     */
    public static accesosCancelarAcceso(
        accesoId: string,
    ): CancelablePromise<AccesoRead> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/accesos/{acceso_id}/cancelar',
            path: {
                'acceso_id': accesoId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
