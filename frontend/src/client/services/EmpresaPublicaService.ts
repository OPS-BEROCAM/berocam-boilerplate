/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { EmpresaPublicaRead } from '../models/EmpresaPublicaRead';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class EmpresaPublicaService {
    /**
     * Get Empresa Publica
     * @returns EmpresaPublicaRead Successful Response
     * @throws ApiError
     */
    public static empresaPublicaGetEmpresaPublica(): CancelablePromise<EmpresaPublicaRead> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/public/empresa',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
