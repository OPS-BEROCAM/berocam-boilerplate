/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class CronService {
    /**
     * Run Daily
     * @param debug
     * @param dry
     * @param xCronKey
     * @returns any Successful Response
     * @throws ApiError
     */
    public static cronRunDaily(
        debug: boolean = false,
        dry: boolean = false,
        xCronKey?: string,
    ): CancelablePromise<any> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/cron/run-daily',
            headers: {
                'x-cron-key': xCronKey,
            },
            query: {
                'debug': debug,
                'dry': dry,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
