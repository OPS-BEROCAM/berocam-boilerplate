/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class PricingService {
    /**
     * Rebuild Pricing Endpoint
     * Recompila las reglas de pricing de un servicio:
     *
     * - Genera/actualiza pricing_params (+versión).
     * - Genera/actualiza post_pricing_params/post_pricing_formula.
     * - Persiste las fórmulas AST por opción.
     *
     * Devuelve un resumen con:
     * - moneda de la fórmula,
     * - versión de pricing_params,
     * - inconsistencias detectadas (si las hay),
     * - estado general.
     * @param servicioId ID del servicio (svc_id)
     * @returns any Successful Response
     * @throws ApiError
     */
    public static pricingRebuildPricingEndpoint(
        servicioId: string,
    ): CancelablePromise<any> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/servicios/{servicio_id}/rebuild_pricing',
            path: {
                'servicio_id': servicioId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Rebuild Pricing Endpoint V2
     * Recompila pricing a nivel de servicio, actualizando:
     * - pricing_params (+versión)
     * - post_pricing_params/post_pricing_formula
     * - fórmulas por opción
     * @param servicioId ID del servicio (svc_id)
     * @returns any Successful Response
     * @throws ApiError
     */
    public static pricingRebuildPricingEndpointV2(
        servicioId: string,
    ): CancelablePromise<any> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/servicios/{servicio_id}/rebuild_pricing_v2',
            path: {
                'servicio_id': servicioId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
