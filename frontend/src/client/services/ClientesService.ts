/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { ClienteCreate } from '../models/ClienteCreate';
import type { ClienteOut } from '../models/ClienteOut';
import type { ClienteUpdate } from '../models/ClienteUpdate';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class ClientesService {
    /**
     * Listar Clientes
     * @returns ClienteOut Successful Response
     * @throws ApiError
     */
    public static clientesListarClientes(): CancelablePromise<Array<ClienteOut>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/clientes/',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Crear Cliente
     * @param requestBody
     * @returns ClienteOut Successful Response
     * @throws ApiError
     */
    public static clientesCrearCliente(
        requestBody: ClienteCreate,
    ): CancelablePromise<ClienteOut> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/clientes/',
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Obtener Cliente By Doc
     * @param numeroDocumento
     * @returns ClienteOut Successful Response
     * @throws ApiError
     */
    public static clientesObtenerClienteByDoc(
        numeroDocumento: string,
    ): CancelablePromise<ClienteOut> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/clientes/documento/{numero_documento}',
            path: {
                'numero_documento': numeroDocumento,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Obtener Cliente
     * @param clienteId
     * @returns ClienteOut Successful Response
     * @throws ApiError
     */
    public static clientesObtenerCliente(
        clienteId: string,
    ): CancelablePromise<ClienteOut> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/clientes/{cliente_id}',
            path: {
                'cliente_id': clienteId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Actualizar Cliente
     * @param clienteId
     * @param requestBody
     * @returns ClienteOut Successful Response
     * @throws ApiError
     */
    public static clientesActualizarCliente(
        clienteId: string,
        requestBody: ClienteUpdate,
    ): CancelablePromise<ClienteOut> {
        return __request(OpenAPI, {
            method: 'PUT',
            url: '/clientes/{cliente_id}',
            path: {
                'cliente_id': clienteId,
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
     * Eliminar Cliente
     * @param clienteId
     * @returns void
     * @throws ApiError
     */
    public static clientesEliminarCliente(
        clienteId: string,
    ): CancelablePromise<void> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/clientes/{cliente_id}',
            path: {
                'cliente_id': clienteId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Obtener Cliente Por Usuario
     * @param userId
     * @returns ClienteOut Successful Response
     * @throws ApiError
     */
    public static clientesObtenerClientePorUsuario(
        userId: string,
    ): CancelablePromise<ClienteOut> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/clientes/usuario/{user_id}',
            path: {
                'user_id': userId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
