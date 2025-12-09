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
     * - Para cada OpcionServicio con regla_precio:
     * • genera/actualiza pricing_formula_ast (+version),
     * - Genera/actualiza Servicio.pricing_params (+version).
     *
     * Devuelve un resumen con:
     * - estado por opción,
     * - estado de pricing_params.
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
}
