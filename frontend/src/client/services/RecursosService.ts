/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { RecursoCreate } from '../models/RecursoCreate';
import type { RecursoDisponibilidadRead } from '../models/RecursoDisponibilidadRead';
import type { RecursoDisponibilidadUpsertRequest } from '../models/RecursoDisponibilidadUpsertRequest';
import type { RecursoRead } from '../models/RecursoRead';
import type { RecursoUpdate } from '../models/RecursoUpdate';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class RecursosService {
    /**
     * Listar Recursos
     * @returns RecursoRead Successful Response
     * @throws ApiError
     */
    public static recursosListarRecursos(): CancelablePromise<Array<RecursoRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/recursos/',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Crear Recurso
     * @param requestBody
     * @returns RecursoRead Successful Response
     * @throws ApiError
     */
    public static recursosCrearRecurso(
        requestBody: RecursoCreate,
    ): CancelablePromise<RecursoRead> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/recursos/',
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Obtener Recurso
     * @param recursoId
     * @returns RecursoRead Successful Response
     * @throws ApiError
     */
    public static recursosObtenerRecurso(
        recursoId: string,
    ): CancelablePromise<RecursoRead> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/recursos/{recurso_id}',
            path: {
                'recurso_id': recursoId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Actualizar Recurso
     * @param recursoId
     * @param requestBody
     * @returns RecursoRead Successful Response
     * @throws ApiError
     */
    public static recursosActualizarRecurso(
        recursoId: string,
        requestBody: RecursoUpdate,
    ): CancelablePromise<RecursoRead> {
        return __request(OpenAPI, {
            method: 'PUT',
            url: '/recursos/{recurso_id}',
            path: {
                'recurso_id': recursoId,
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
     * Eliminar Recurso
     * @param recursoId
     * @returns any Successful Response
     * @throws ApiError
     */
    public static recursosEliminarRecurso(
        recursoId: string,
    ): CancelablePromise<any> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/recursos/{recurso_id}',
            path: {
                'recurso_id': recursoId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Listar Disponibilidad Recurso
     * @param recursoId
     * @returns RecursoDisponibilidadRead Successful Response
     * @throws ApiError
     */
    public static recursosListarDisponibilidadRecurso(
        recursoId: string,
    ): CancelablePromise<Array<RecursoDisponibilidadRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/recursos/{recurso_id}/disponibilidad',
            path: {
                'recurso_id': recursoId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Upsert Disponibilidad Recurso
     * @param recursoId
     * @param requestBody
     * @returns RecursoDisponibilidadRead Successful Response
     * @throws ApiError
     */
    public static recursosUpsertDisponibilidadRecurso(
        recursoId: string,
        requestBody: RecursoDisponibilidadUpsertRequest,
    ): CancelablePromise<Array<RecursoDisponibilidadRead>> {
        return __request(OpenAPI, {
            method: 'PUT',
            url: '/recursos/{recurso_id}/disponibilidad',
            path: {
                'recurso_id': recursoId,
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
