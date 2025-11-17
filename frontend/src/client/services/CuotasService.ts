/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { CuotaCreate } from '../models/CuotaCreate';
import type { CuotaRead } from '../models/CuotaRead';
import type { CuotaUpdate } from '../models/CuotaUpdate';
import type { EstadoCuota } from '../models/EstadoCuota';
import type { MarcarPagadaPayload } from '../models/MarcarPagadaPayload';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class CuotasService {
    /**
     * Buscar Cuotas
     * Lista cuotas de comunidad con filtros:
     * - dirección
     * - cliente
     * - año/mes
     * - estado de pago
     * - búsqueda por texto (propietario, dirección, etc.)
     * @param direccionId
     * @param clienteId
     * @param anio
     * @param mes
     * @param estadoPago
     * @param q
     * @param limit
     * @param offset
     * @returns CuotaRead Successful Response
     * @throws ApiError
     */
    public static cuotasBuscarCuotas(
        direccionId?: (string | null),
        clienteId?: (string | null),
        anio?: (number | null),
        mes?: (number | null),
        estadoPago?: (EstadoCuota | null),
        q?: (string | null),
        limit: number = 200,
        offset?: number,
    ): CancelablePromise<Array<CuotaRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/cuotas/',
            query: {
                'direccion_id': direccionId,
                'cliente_id': clienteId,
                'anio': anio,
                'mes': mes,
                'estado_pago': estadoPago,
                'q': q,
                'limit': limit,
                'offset': offset,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Crear Cuota
     * Crea una nueva cuota de comunidad para una dirección/propietario/mes.
     * @param requestBody
     * @returns CuotaRead Successful Response
     * @throws ApiError
     */
    public static cuotasCrearCuota(
        requestBody: CuotaCreate,
    ): CancelablePromise<CuotaRead> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/cuotas/',
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Obtener Cuota
     * @param cuotaId
     * @returns CuotaRead Successful Response
     * @throws ApiError
     */
    public static cuotasObtenerCuota(
        cuotaId: string,
    ): CancelablePromise<CuotaRead> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/cuotas/{cuota_id}',
            path: {
                'cuota_id': cuotaId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Actualizar Cuota
     * @param cuotaId
     * @param requestBody
     * @returns CuotaRead Successful Response
     * @throws ApiError
     */
    public static cuotasActualizarCuota(
        cuotaId: string,
        requestBody: CuotaUpdate,
    ): CancelablePromise<CuotaRead> {
        return __request(OpenAPI, {
            method: 'PATCH',
            url: '/cuotas/{cuota_id}',
            path: {
                'cuota_id': cuotaId,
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
     * Marcar Cuota Pagada
     * Marca una cuota como pagada.
     * Si no se indica fecha_pago, se usa la fecha de hoy.
     * @param cuotaId
     * @param requestBody
     * @returns CuotaRead Successful Response
     * @throws ApiError
     */
    public static cuotasMarcarCuotaPagada(
        cuotaId: string,
        requestBody: MarcarPagadaPayload,
    ): CancelablePromise<CuotaRead> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/cuotas/{cuota_id}/marcar-pagada',
            path: {
                'cuota_id': cuotaId,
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
