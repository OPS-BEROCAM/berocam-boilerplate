/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class DisponibilidadService {
    /**
     * Consultar Disponibilidad
     * @param zonaId
     * @param tipoServicioId
     * @param fecha
     * @returns any Successful Response
     * @throws ApiError
     */
    public static disponibilidadConsultarDisponibilidad(
        zonaId: string,
        tipoServicioId: string,
        fecha: string,
    ): CancelablePromise<any> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/disponibilidad/',
            query: {
                'zona_id': zonaId,
                'tipo_servicio_id': tipoServicioId,
                'fecha': fecha,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
