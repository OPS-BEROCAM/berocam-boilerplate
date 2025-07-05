/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { RoleRead } from '../models/RoleRead';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class RolesService {
    /**
     * Get Roles
     * Listar todos los roles disponibles.
     * @returns RoleRead Successful Response
     * @throws ApiError
     */
    public static rolesGetRoles(): CancelablePromise<Array<RoleRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/roles/',
            errors: {
                404: `Not found`,
            },
        });
    }
}
