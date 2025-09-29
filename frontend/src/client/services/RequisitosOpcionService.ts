/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { RequisitoBody } from '../models/RequisitoBody';
import type { TipoServicioRecursoCreate } from '../models/TipoServicioRecursoCreate';
import type { TipoServicioRecursoRead } from '../models/TipoServicioRecursoRead';
import type { TipoServicioRecursoUpdate } from '../models/TipoServicioRecursoUpdate';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class RequisitosOpcionService {
    /**
     * Listar Requisitos
     * @param opcionServicioId
     * @returns TipoServicioRecursoRead Successful Response
     * @throws ApiError
     */
    public static requisitosOpcionListarRequisitos(
        opcionServicioId: string,
    ): CancelablePromise<Array<TipoServicioRecursoRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/requisitos-opcion/',
            query: {
                'opcion_servicio_id': opcionServicioId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Crear Requisito
     * @param requestBody
     * @returns TipoServicioRecursoRead Successful Response
     * @throws ApiError
     */
    public static requisitosOpcionCrearRequisito(
        requestBody: TipoServicioRecursoCreate,
    ): CancelablePromise<TipoServicioRecursoRead> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/requisitos-opcion/',
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Obtener Requisito
     * @param requisitoId
     * @returns TipoServicioRecursoRead Successful Response
     * @throws ApiError
     */
    public static requisitosOpcionObtenerRequisito(
        requisitoId: string,
    ): CancelablePromise<TipoServicioRecursoRead> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/requisitos-opcion/{requisito_id}',
            path: {
                'requisito_id': requisitoId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Actualizar Requisito
     * @param requisitoId
     * @param requestBody
     * @returns TipoServicioRecursoRead Successful Response
     * @throws ApiError
     */
    public static requisitosOpcionActualizarRequisito(
        requisitoId: string,
        requestBody: TipoServicioRecursoUpdate,
    ): CancelablePromise<TipoServicioRecursoRead> {
        return __request(OpenAPI, {
            method: 'PUT',
            url: '/requisitos-opcion/{requisito_id}',
            path: {
                'requisito_id': requisitoId,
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
     * Eliminar Requisito
     * @param requisitoId
     * @returns any Successful Response
     * @throws ApiError
     */
    public static requisitosOpcionEliminarRequisito(
        requisitoId: string,
    ): CancelablePromise<any> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/requisitos-opcion/{requisito_id}',
            path: {
                'requisito_id': requisitoId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Listar Requisitos Por Opcion Path
     * @param opcionId
     * @returns TipoServicioRecursoRead Successful Response
     * @throws ApiError
     */
    public static requisitosOpcionListarRequisitosPorOpcionPath(
        opcionId: string,
    ): CancelablePromise<Array<TipoServicioRecursoRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/requisitos-opcion/opciones-servicio/{opcion_id}/requisitos',
            path: {
                'opcion_id': opcionId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Crear Requisito En Opcion Path
     * @param opcionId
     * @param requestBody
     * @returns TipoServicioRecursoRead Successful Response
     * @throws ApiError
     */
    public static requisitosOpcionCrearRequisitoEnOpcionPath(
        opcionId: string,
        requestBody: RequisitoBody,
    ): CancelablePromise<TipoServicioRecursoRead> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/requisitos-opcion/opciones-servicio/{opcion_id}/requisitos',
            path: {
                'opcion_id': opcionId,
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
