/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { DireccionCreate } from '../models/DireccionCreate';
import type { DireccionRead } from '../models/DireccionRead';
import type { DireccionUpdate } from '../models/DireccionUpdate';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class DireccionService {
    /**
     * Listar Direcciones
     * @returns DireccionRead Successful Response
     * @throws ApiError
     */
    public static direccionListarDirecciones(): CancelablePromise<Array<DireccionRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/direcciones/',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Crear Direccion
     * @param requestBody
     * @returns DireccionRead Successful Response
     * @throws ApiError
     */
    public static direccionCrearDireccion(
        requestBody: DireccionCreate,
    ): CancelablePromise<DireccionRead> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/direcciones/',
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Obtener Direccion
     * @param id
     * @returns DireccionRead Successful Response
     * @throws ApiError
     */
    public static direccionObtenerDireccion(
        id: string,
    ): CancelablePromise<DireccionRead> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/direcciones/{id}',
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
     * Actualizar Direccion
     * @param id
     * @param requestBody
     * @returns DireccionRead Successful Response
     * @throws ApiError
     */
    public static direccionActualizarDireccion(
        id: string,
        requestBody: DireccionUpdate,
    ): CancelablePromise<DireccionRead> {
        return __request(OpenAPI, {
            method: 'PUT',
            url: '/direcciones/{id}',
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
     * Eliminar Direccion
     * @param id
     * @returns DireccionRead Successful Response
     * @throws ApiError
     */
    public static direccionEliminarDireccion(
        id: string,
    ): CancelablePromise<DireccionRead> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/direcciones/{id}',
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
     * Listar Direcciones Por Cuenta
     * @param cuentaId
     * @returns DireccionRead Successful Response
     * @throws ApiError
     */
    public static direccionListarDireccionesPorCuenta(
        cuentaId: string,
    ): CancelablePromise<Array<DireccionRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/direcciones/cuenta/{cuenta_id}',
            path: {
                'cuenta_id': cuentaId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
