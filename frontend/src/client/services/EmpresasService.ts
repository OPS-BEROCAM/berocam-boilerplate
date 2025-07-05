/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { EmpresaCreate } from '../models/EmpresaCreate';
import type { EmpresaOut } from '../models/EmpresaOut';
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
}
