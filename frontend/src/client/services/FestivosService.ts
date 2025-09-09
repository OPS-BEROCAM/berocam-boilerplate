/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { FestivoZonaCreate } from '../models/FestivoZonaCreate';
import type { FestivoZonaRead } from '../models/FestivoZonaRead';
import type { FestivoZonaUpdate } from '../models/FestivoZonaUpdate';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class FestivosService {
    /**
     * Listar Festivos
     * @param zonaId
     * @returns FestivoZonaRead Successful Response
     * @throws ApiError
     */
    public static festivosListarFestivos(
        zonaId?: (string | null),
    ): CancelablePromise<Array<FestivoZonaRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/festivos/',
            query: {
                'zona_id': zonaId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Crear Festivo
     * @param requestBody
     * @returns FestivoZonaRead Successful Response
     * @throws ApiError
     */
    public static festivosCrearFestivo(
        requestBody: FestivoZonaCreate,
    ): CancelablePromise<FestivoZonaRead> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/festivos/',
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Actualizar Festivo
     * @param festivoId
     * @param requestBody
     * @returns FestivoZonaRead Successful Response
     * @throws ApiError
     */
    public static festivosActualizarFestivo(
        festivoId: string,
        requestBody: FestivoZonaUpdate,
    ): CancelablePromise<FestivoZonaRead> {
        return __request(OpenAPI, {
            method: 'PUT',
            url: '/festivos/{festivo_id}',
            path: {
                'festivo_id': festivoId,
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
     * Eliminar Festivo
     * @param festivoId
     * @returns any Successful Response
     * @throws ApiError
     */
    public static festivosEliminarFestivo(
        festivoId: string,
    ): CancelablePromise<any> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/festivos/{festivo_id}',
            path: {
                'festivo_id': festivoId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
