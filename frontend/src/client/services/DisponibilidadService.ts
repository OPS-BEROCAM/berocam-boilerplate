/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { DisponibilidadResponse } from '../models/DisponibilidadResponse';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class DisponibilidadService {
    /**
     * Consultar Disponibilidad
     * - Requiere: zona_id y fecha.
     * - Y al menos uno de: tipo_servicio_id, duracion_minutos, orden_id.
     * - Si viene orden_id, la duración es la del servicio más largo de la orden (duración + buffer).
     * @param zonaId
     * @param fecha
     * @param limit
     * @param tipoServicioId
     * @param opcionServicioId
     * @param duracionMinutos
     * @param ordenId
     * @param preferHora
     * @param ignoreAsignacionId
     * @returns DisponibilidadResponse Successful Response
     * @throws ApiError
     */
    public static disponibilidadConsultarDisponibilidad(
        zonaId: string,
        fecha: string,
        limit: number = 10,
        tipoServicioId?: (string | null),
        opcionServicioId?: (string | null),
        duracionMinutos?: (number | null),
        ordenId?: (string | null),
        preferHora?: (string | null),
        ignoreAsignacionId?: (string | null),
    ): CancelablePromise<DisponibilidadResponse> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/disponibilidad/',
            query: {
                'limit': limit,
                'zona_id': zonaId,
                'fecha': fecha,
                'tipo_servicio_id': tipoServicioId,
                'opcion_servicio_id': opcionServicioId,
                'duracion_minutos': duracionMinutos,
                'orden_id': ordenId,
                'prefer_hora': preferHora,
                'ignore_asignacion_id': ignoreAsignacionId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
