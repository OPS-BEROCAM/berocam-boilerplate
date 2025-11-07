/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { EnviarQROperadorRequest } from '../models/EnviarQROperadorRequest';
import type { EnviarQROperadorResponse } from '../models/EnviarQROperadorResponse';
import type { OrdenAsignarResponsableRequest } from '../models/OrdenAsignarResponsableRequest';
import type { OrdenAsignarResponsableResponse } from '../models/OrdenAsignarResponsableResponse';
import type { OrdenCambioEstado } from '../models/OrdenCambioEstado';
import type { OrdenServicioCreate } from '../models/OrdenServicioCreate';
import type { OrdenServicioRead } from '../models/OrdenServicioRead';
import type { OrdenServicioUpdate } from '../models/OrdenServicioUpdate';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class OrdenServicioService {
    /**
     * Crear Orden Servicio
     * @param requestBody
     * @param forzar
     * @returns OrdenServicioRead Successful Response
     * @throws ApiError
     */
    public static ordenServicioCrearOrdenServicio(
        requestBody: OrdenServicioCreate,
        forzar: boolean = false,
    ): CancelablePromise<OrdenServicioRead> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/ordenes-servicio/',
            query: {
                'forzar': forzar,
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
     * Listar Ordenes Servicio
     * @returns OrdenServicioRead Successful Response
     * @throws ApiError
     */
    public static ordenServicioListarOrdenesServicio(): CancelablePromise<Array<OrdenServicioRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/ordenes-servicio/',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Listar Ordenes Por Cliente
     * @param clienteId
     * @returns OrdenServicioRead Successful Response
     * @throws ApiError
     */
    public static ordenServicioListarOrdenesPorCliente(
        clienteId: string,
    ): CancelablePromise<Array<OrdenServicioRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/ordenes-servicio/cliente/{cliente_id}',
            path: {
                'cliente_id': clienteId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Obtener Orden Servicio
     * @param ordenId
     * @returns OrdenServicioRead Successful Response
     * @throws ApiError
     */
    public static ordenServicioObtenerOrdenServicio(
        ordenId: string,
    ): CancelablePromise<OrdenServicioRead> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/ordenes-servicio/{orden_id}',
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
     * Actualizar Orden Servicio
     * @param ordenId
     * @param requestBody
     * @returns OrdenServicioRead Successful Response
     * @throws ApiError
     */
    public static ordenServicioActualizarOrdenServicio(
        ordenId: string,
        requestBody: OrdenServicioUpdate,
    ): CancelablePromise<OrdenServicioRead> {
        return __request(OpenAPI, {
            method: 'PATCH',
            url: '/ordenes-servicio/{orden_id}',
            path: {
                'orden_id': ordenId,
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
     * Eliminar Orden Servicio
     * @param ordenId
     * @returns void
     * @throws ApiError
     */
    public static ordenServicioEliminarOrdenServicio(
        ordenId: string,
    ): CancelablePromise<void> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/ordenes-servicio/{orden_id}',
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
     * Enviar Qr Operador
     * Envía al OPERADOR DE CAMPO un enlace con el QR de acceso para esta orden.
     * De momento lo mandamos por WhatsApp al teléfono indicado.
     * @param ordenId
     * @param requestBody
     * @returns EnviarQROperadorResponse Successful Response
     * @throws ApiError
     */
    public static ordenServicioEnviarQrOperador(
        ordenId: string,
        requestBody: EnviarQROperadorRequest,
    ): CancelablePromise<EnviarQROperadorResponse> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/ordenes-servicio/{orden_id}/enviar-qr-operador',
            path: {
                'orden_id': ordenId,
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
     * Asignar Responsable Orden
     * @param ordenId
     * @param requestBody
     * @returns OrdenAsignarResponsableResponse Successful Response
     * @throws ApiError
     */
    public static ordenServicioAsignarResponsableOrden(
        ordenId: string,
        requestBody: OrdenAsignarResponsableRequest,
    ): CancelablePromise<OrdenAsignarResponsableResponse> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/ordenes-servicio/{orden_id}/asignar-responsable',
            path: {
                'orden_id': ordenId,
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
     * Cambiar Estado Orden
     * @param ordenId
     * @param requestBody
     * @param forzar
     * @returns OrdenServicioRead Successful Response
     * @throws ApiError
     */
    public static ordenServicioCambiarEstadoOrden(
        ordenId: string,
        requestBody: OrdenCambioEstado,
        forzar: boolean = false,
    ): CancelablePromise<OrdenServicioRead> {
        return __request(OpenAPI, {
            method: 'PUT',
            url: '/ordenes-servicio/{orden_id}/estado',
            path: {
                'orden_id': ordenId,
            },
            query: {
                'forzar': forzar,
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
