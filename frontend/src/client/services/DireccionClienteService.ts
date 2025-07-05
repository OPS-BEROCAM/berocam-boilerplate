/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { DireccionClienteCreate } from '../models/DireccionClienteCreate';
import type { DireccionClienteRead } from '../models/DireccionClienteRead';
import type { DireccionClienteUpdate } from '../models/DireccionClienteUpdate';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class DireccionClienteService {
    /**
     * Listar Direcciones
     * @returns DireccionClienteRead Successful Response
     * @throws ApiError
     */
    public static direccionClienteListarDirecciones(): CancelablePromise<Array<DireccionClienteRead>> {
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
     * @returns DireccionClienteRead Successful Response
     * @throws ApiError
     */
    public static direccionClienteCrearDireccion(
        requestBody: DireccionClienteCreate,
    ): CancelablePromise<DireccionClienteRead> {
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
     * @returns DireccionClienteRead Successful Response
     * @throws ApiError
     */
    public static direccionClienteObtenerDireccion(
        id: string,
    ): CancelablePromise<DireccionClienteRead> {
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
     * @returns DireccionClienteRead Successful Response
     * @throws ApiError
     */
    public static direccionClienteActualizarDireccion(
        id: string,
        requestBody: DireccionClienteUpdate,
    ): CancelablePromise<DireccionClienteRead> {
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
     * @returns DireccionClienteRead Successful Response
     * @throws ApiError
     */
    public static direccionClienteEliminarDireccion(
        id: string,
    ): CancelablePromise<DireccionClienteRead> {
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
     * Listar Direcciones Por Cliente
     * @param clienteId
     * @returns DireccionClienteRead Successful Response
     * @throws ApiError
     */
    public static direccionClienteListarDireccionesPorCliente(
        clienteId: string,
    ): CancelablePromise<Array<DireccionClienteRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/direcciones/cliente/{cliente_id}',
            path: {
                'cliente_id': clienteId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
