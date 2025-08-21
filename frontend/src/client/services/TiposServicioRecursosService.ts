/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { TipoServicioRecursoCreate } from '../models/TipoServicioRecursoCreate';
import type { TipoServicioRecursoRead } from '../models/TipoServicioRecursoRead';
import type { TipoServicioRecursoUpdate } from '../models/TipoServicioRecursoUpdate';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class TiposServicioRecursosService {
    /**
     * Listar Requerimientos
     * @param tipoServicioId
     * @returns TipoServicioRecursoRead Successful Response
     * @throws ApiError
     */
    public static tiposServicioRecursosListarRequerimientos(
        tipoServicioId: string,
    ): CancelablePromise<Array<TipoServicioRecursoRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/tipos-servicio-recursos/',
            query: {
                'tipo_servicio_id': tipoServicioId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Crear Requerimiento
     * @param requestBody
     * @returns TipoServicioRecursoRead Successful Response
     * @throws ApiError
     */
    public static tiposServicioRecursosCrearRequerimiento(
        requestBody: TipoServicioRecursoCreate,
    ): CancelablePromise<TipoServicioRecursoRead> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/tipos-servicio-recursos/',
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Obtener Requerimiento
     * @param requerimientoId
     * @returns TipoServicioRecursoRead Successful Response
     * @throws ApiError
     */
    public static tiposServicioRecursosObtenerRequerimiento(
        requerimientoId: string,
    ): CancelablePromise<TipoServicioRecursoRead> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/tipos-servicio-recursos/{requerimiento_id}',
            path: {
                'requerimiento_id': requerimientoId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Actualizar Requerimiento
     * @param requerimientoId
     * @param requestBody
     * @returns TipoServicioRecursoRead Successful Response
     * @throws ApiError
     */
    public static tiposServicioRecursosActualizarRequerimiento(
        requerimientoId: string,
        requestBody: TipoServicioRecursoUpdate,
    ): CancelablePromise<TipoServicioRecursoRead> {
        return __request(OpenAPI, {
            method: 'PUT',
            url: '/tipos-servicio-recursos/{requerimiento_id}',
            path: {
                'requerimiento_id': requerimientoId,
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
     * Eliminar Requerimiento
     * @param requerimientoId
     * @returns any Successful Response
     * @throws ApiError
     */
    public static tiposServicioRecursosEliminarRequerimiento(
        requerimientoId: string,
    ): CancelablePromise<any> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/tipos-servicio-recursos/{requerimiento_id}',
            path: {
                'requerimiento_id': requerimientoId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
