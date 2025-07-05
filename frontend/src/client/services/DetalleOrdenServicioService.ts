/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { DetalleOrdenServicioCreate } from '../models/DetalleOrdenServicioCreate';
import type { DetalleOrdenServicioRead } from '../models/DetalleOrdenServicioRead';
import type { DetalleOrdenServicioUpdate } from '../models/DetalleOrdenServicioUpdate';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class DetalleOrdenServicioService {
    /**
     * Crear Detalle Orden Servicio
     * @param requestBody
     * @returns DetalleOrdenServicioRead Successful Response
     * @throws ApiError
     */
    public static detalleOrdenServicioCrearDetalleOrdenServicio(
        requestBody: DetalleOrdenServicioCreate,
    ): CancelablePromise<DetalleOrdenServicioRead> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/ordenes-servicio/detalle/',
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Listar Detalles Por Orden
     * @param ordenId
     * @returns DetalleOrdenServicioRead Successful Response
     * @throws ApiError
     */
    public static detalleOrdenServicioListarDetallesPorOrden(
        ordenId: string,
    ): CancelablePromise<Array<DetalleOrdenServicioRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/ordenes-servicio/detalle/orden/{orden_id}',
            path: {
                'orden_id': ordenId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Actualizar Detalle Orden Servicio
     * @param detalleId
     * @param requestBody
     * @returns DetalleOrdenServicioRead Successful Response
     * @throws ApiError
     */
    public static detalleOrdenServicioActualizarDetalleOrdenServicio(
        detalleId: string,
        requestBody: DetalleOrdenServicioUpdate,
    ): CancelablePromise<DetalleOrdenServicioRead> {
        return __request(OpenAPI, {
            method: 'PATCH',
            url: '/ordenes-servicio/detalle/{detalle_id}',
            path: {
                'detalle_id': detalleId,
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
     * Eliminar Detalle Orden Servicio
     * @param detalleId
     * @returns void
     * @throws ApiError
     */
    public static detalleOrdenServicioEliminarDetalleOrdenServicio(
        detalleId: string,
    ): CancelablePromise<void> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/ordenes-servicio/detalle/{detalle_id}',
            path: {
                'detalle_id': detalleId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
