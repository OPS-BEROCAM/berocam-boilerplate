/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { ContactoCreate } from '../models/ContactoCreate';
import type { ContactoRead } from '../models/ContactoRead';
import type { ContactoUpdate } from '../models/ContactoUpdate';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class ContactosService {
    /**
     * Listar Contactos
     * @param skip
     * @param limit
     * @returns ContactoRead Successful Response
     * @throws ApiError
     */
    public static contactosListarContactos(
        skip?: number,
        limit: number = 100,
    ): CancelablePromise<Array<ContactoRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/contactos/',
            query: {
                'skip': skip,
                'limit': limit,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Crear Contacto
     * @param requestBody
     * @returns ContactoRead Successful Response
     * @throws ApiError
     */
    public static contactosCrearContacto(
        requestBody: ContactoCreate,
    ): CancelablePromise<ContactoRead> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/contactos/',
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Obtener Contacto
     * @param contactoId
     * @returns ContactoRead Successful Response
     * @throws ApiError
     */
    public static contactosObtenerContacto(
        contactoId: string,
    ): CancelablePromise<ContactoRead> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/contactos/{contacto_id}',
            path: {
                'contacto_id': contactoId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Actualizar Contacto
     * @param contactoId
     * @param requestBody
     * @returns ContactoRead Successful Response
     * @throws ApiError
     */
    public static contactosActualizarContacto(
        contactoId: string,
        requestBody: ContactoUpdate,
    ): CancelablePromise<ContactoRead> {
        return __request(OpenAPI, {
            method: 'PUT',
            url: '/contactos/{contacto_id}',
            path: {
                'contacto_id': contactoId,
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
     * Eliminar Contacto
     * @param contactoId
     * @returns any Successful Response
     * @throws ApiError
     */
    public static contactosEliminarContacto(
        contactoId: string,
    ): CancelablePromise<any> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/contactos/{contacto_id}',
            path: {
                'contacto_id': contactoId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
