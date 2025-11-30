/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { EmpresaCreate } from '../models/EmpresaCreate';
import type { EmpresaFunctionsOut } from '../models/EmpresaFunctionsOut';
import type { EmpresaOut } from '../models/EmpresaOut';
import type { EmpresaUpdate } from '../models/EmpresaUpdate';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class EmpresasService {
    /**
     * Crear Empresa
     * @param requestBody
     * @returns EmpresaOut Successful Response
     * @throws ApiError
     */
    public static empresasCrearEmpresa(
        requestBody: EmpresaCreate,
    ): CancelablePromise<EmpresaOut> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/empresas/',
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Obtener Empresa Por Dominio
     * @param dominioBusqueda
     * @returns EmpresaOut Successful Response
     * @throws ApiError
     */
    public static empresasObtenerEmpresaPorDominio(
        dominioBusqueda: string,
    ): CancelablePromise<EmpresaOut> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/empresas/dominio/{dominio_busqueda}',
            path: {
                'dominio_busqueda': dominioBusqueda,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Obtener Funciones Empresa Por Dominio
     * Devuelve la lista de códigos de función habilitados para una empresa,
     * identificada por su dominio.
     * @param dominioBusqueda
     * @returns EmpresaFunctionsOut Successful Response
     * @throws ApiError
     */
    public static empresasObtenerFuncionesEmpresaPorDominio(
        dominioBusqueda: string,
    ): CancelablePromise<EmpresaFunctionsOut> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/empresas/dominio/{dominio_busqueda}/functions',
            path: {
                'dominio_busqueda': dominioBusqueda,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Actualizar Empresa
     * @param empresaId
     * @param requestBody
     * @returns EmpresaOut Successful Response
     * @throws ApiError
     */
    public static empresasActualizarEmpresa(
        empresaId: string,
        requestBody: EmpresaUpdate,
    ): CancelablePromise<EmpresaOut> {
        return __request(OpenAPI, {
            method: 'PUT',
            url: '/empresas/{empresa_id}',
            path: {
                'empresa_id': empresaId,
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
