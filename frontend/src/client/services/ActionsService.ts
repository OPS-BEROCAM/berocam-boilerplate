/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class ActionsService {
    /**
     * Action Confirm
     * @param dominio
     * @param token
     * @param evId ID del scheduled_event (opcional)
     * @returns any Successful Response
     * @throws ApiError
     */
    public static actionsActionConfirm(
        dominio: string,
        token: string,
        evId?: (string | null),
    ): CancelablePromise<any> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/actions/confirm',
            query: {
                'dominio': dominio,
                'token': token,
                'ev_id': evId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Action Cancel
     * @param dominio
     * @param token
     * @param evId ID del scheduled_event (opcional)
     * @returns any Successful Response
     * @throws ApiError
     */
    public static actionsActionCancel(
        dominio: string,
        token: string,
        evId?: (string | null),
    ): CancelablePromise<any> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/actions/cancel',
            query: {
                'dominio': dominio,
                'token': token,
                'ev_id': evId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
