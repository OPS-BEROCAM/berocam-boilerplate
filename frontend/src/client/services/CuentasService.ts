/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { CuentaConContactoCreate } from '../models/CuentaConContactoCreate';
import type { CuentaCreate } from '../models/CuentaCreate';
import type { CuentaOut } from '../models/CuentaOut';
import type { CuentaUpdate } from '../models/CuentaUpdate';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class CuentasService {
    /**
     * Listar Cuentas
     * @returns CuentaOut Successful Response
     * @throws ApiError
     */
    public static cuentasListarCuentas(): CancelablePromise<Array<CuentaOut>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/cuentas/',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Crear Cuenta
     * @param requestBody
     * @returns CuentaOut Successful Response
     * @throws ApiError
     */
    public static cuentasCrearCuenta(
        requestBody: CuentaCreate,
    ): CancelablePromise<CuentaOut> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/cuentas/',
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Obtener Cuenta By Doc
     * @param numeroDocumento
     * @returns CuentaOut Successful Response
     * @throws ApiError
     */
    public static cuentasObtenerCuentaByDoc(
        numeroDocumento: string,
    ): CancelablePromise<CuentaOut> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/cuentas/documento/{numero_documento}',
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
     * Obtener Cuenta
     * @param cuentaId
     * @returns CuentaOut Successful Response
     * @throws ApiError
     */
    public static cuentasObtenerCuenta(
        cuentaId: string,
    ): CancelablePromise<CuentaOut> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/cuentas/{cuenta_id}',
            path: {
                'cuenta_id': cuentaId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Actualizar Cuenta
     * @param cuentaId
     * @param requestBody
     * @returns CuentaOut Successful Response
     * @throws ApiError
     */
    public static cuentasActualizarCuenta(
        cuentaId: string,
        requestBody: CuentaUpdate,
    ): CancelablePromise<CuentaOut> {
        return __request(OpenAPI, {
            method: 'PUT',
            url: '/cuentas/{cuenta_id}',
            path: {
                'cuenta_id': cuentaId,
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
     * Eliminar Cuenta
     * @param cuentaId
     * @returns void
     * @throws ApiError
     */
    public static cuentasEliminarCuenta(
        cuentaId: string,
    ): CancelablePromise<void> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/cuentas/{cuenta_id}',
            path: {
                'cuenta_id': cuentaId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Obtener Cuentas Por Usuario
     * @param userId
     * @returns CuentaOut Successful Response
     * @throws ApiError
     */
    public static cuentasObtenerCuentasPorUsuario(
        userId: string,
    ): CancelablePromise<Array<CuentaOut>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/cuentas/usuario/{user_id}',
            path: {
                'user_id': userId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Crear Cuenta Con Contacto
     * @param requestBody
     * @returns CuentaOut Successful Response
     * @throws ApiError
     */
    public static cuentasCrearCuentaConContacto(
        requestBody: CuentaConContactoCreate,
    ): CancelablePromise<CuentaOut> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/cuentas/crear_con_contacto',
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Quitar Contacto De Cuenta
     * @param cuentaId
     * @param contactoId
     * @returns void
     * @throws ApiError
     */
    public static cuentasQuitarContactoDeCuenta(
        cuentaId: string,
        contactoId: string,
    ): CancelablePromise<void> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/cuentas/{cuenta_id}/contacto/{contacto_id}',
            path: {
                'cuenta_id': cuentaId,
                'contacto_id': contactoId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
