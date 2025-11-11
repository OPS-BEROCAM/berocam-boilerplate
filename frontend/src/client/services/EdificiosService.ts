/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { EdificioCreate } from '../models/EdificioCreate';
import type { EdificioRead } from '../models/EdificioRead';
import type { EdificioUpdate } from '../models/EdificioUpdate';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class EdificiosService {
    /**
     * Listar Edificios
     * @returns EdificioRead Successful Response
     * @throws ApiError
     */
    public static edificiosListarEdificios(): CancelablePromise<Array<EdificioRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/edificios/',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Crear Edificio
     * @param requestBody
     * @returns EdificioRead Successful Response
     * @throws ApiError
     */
    public static edificiosCrearEdificio(
        requestBody: EdificioCreate,
    ): CancelablePromise<EdificioRead> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/edificios/',
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Obtener Edificio
     * @param edificioId
     * @returns EdificioRead Successful Response
     * @throws ApiError
     */
    public static edificiosObtenerEdificio(
        edificioId: string,
    ): CancelablePromise<EdificioRead> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/edificios/{edificio_id}',
            path: {
                'edificio_id': edificioId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Actualizar Edificio
     * @param edificioId
     * @param requestBody
     * @returns EdificioRead Successful Response
     * @throws ApiError
     */
    public static edificiosActualizarEdificio(
        edificioId: string,
        requestBody: EdificioUpdate,
    ): CancelablePromise<EdificioRead> {
        return __request(OpenAPI, {
            method: 'PUT',
            url: '/edificios/{edificio_id}',
            path: {
                'edificio_id': edificioId,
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
     * Borrar Edificio
     * @param edificioId
     * @returns void
     * @throws ApiError
     */
    public static edificiosBorrarEdificio(
        edificioId: string,
    ): CancelablePromise<void> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/edificios/{edificio_id}',
            path: {
                'edificio_id': edificioId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
