/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { EmpresaFunctionCreate } from '../models/EmpresaFunctionCreate';
import type { EmpresaFunctionOut } from '../models/EmpresaFunctionOut';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class EmpresaFunctionsService {
    /**
     * List Empresa Functions
     * Lista todas las funciones asociadas a una empresa (habilitadas o no).
     *
     * Útil para pintar la tabla de checkboxes de funciones en la UI:
     * - luego cruzas con el catálogo global (llm_function) para mostrar code/name.
     * @param empresaId
     * @returns EmpresaFunctionOut Successful Response
     * @throws ApiError
     */
    public static empresaFunctionsListEmpresaFunctions(
        empresaId: string,
    ): CancelablePromise<Array<EmpresaFunctionOut>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/empresa-functions/',
            query: {
                'empresa_id': empresaId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Upsert Empresa Function
     * Alta o actualización de la habilitación de una función para una empresa.
     *
     * - Si empresa+function no existe → crea la entrada.
     * - Si ya existe → actualiza `is_enabled`.
     *
     * Esto está pensado para hacer toggles desde la UI (checkboxes).
     * @param requestBody
     * @returns EmpresaFunctionOut Successful Response
     * @throws ApiError
     */
    public static empresaFunctionsUpsertEmpresaFunction(
        requestBody: EmpresaFunctionCreate,
    ): CancelablePromise<EmpresaFunctionOut> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/empresa-functions/',
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Delete Empresa Function
     * Elimina la relación empresa-función por completo.
     *
     * En la práctica, muchas veces basta con marcar is_enabled = False con
     * el endpoint de upsert, pero este delete permite “limpiar” relaciones
     * si quieres que desaparezcan.
     * @param empresaId
     * @param functionId
     * @returns void
     * @throws ApiError
     */
    public static empresaFunctionsDeleteEmpresaFunction(
        empresaId: string,
        functionId: string,
    ): CancelablePromise<void> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/empresa-functions/',
            query: {
                'empresa_id': empresaId,
                'function_id': functionId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
