/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { ItemCreate } from '../models/ItemCreate';
import type { ItemPublic } from '../models/ItemPublic';
import type { ItemsPublic } from '../models/ItemsPublic';
import type { ItemUpdate } from '../models/ItemUpdate';
import type { Message } from '../models/Message';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class ItemsService {
    /**
     * Read Items
     * @param skip
     * @param limit
     * @returns ItemsPublic Successful Response
     * @throws ApiError
     */
    public static itemsReadItems(
        skip?: number,
        limit: number = 100,
    ): CancelablePromise<ItemsPublic> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/items/',
            query: {
                'skip': skip,
                'limit': limit,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Create Item
     * @param requestBody
     * @returns ItemPublic Successful Response
     * @throws ApiError
     */
    public static itemsCreateItem(
        requestBody: ItemCreate,
    ): CancelablePromise<ItemPublic> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/items/',
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Read Item
     * @param id
     * @returns ItemPublic Successful Response
     * @throws ApiError
     */
    public static itemsReadItem(
        id: string,
    ): CancelablePromise<ItemPublic> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/items/{id}',
            path: {
                'id': id,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Update Item
     * @param id
     * @param requestBody
     * @returns ItemPublic Successful Response
     * @throws ApiError
     */
    public static itemsUpdateItem(
        id: string,
        requestBody: ItemUpdate,
    ): CancelablePromise<ItemPublic> {
        return __request(OpenAPI, {
            method: 'PUT',
            url: '/items/{id}',
            path: {
                'id': id,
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
     * Delete Item
     * @param id
     * @returns Message Successful Response
     * @throws ApiError
     */
    public static itemsDeleteItem(
        id: string,
    ): CancelablePromise<Message> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/items/{id}',
            path: {
                'id': id,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
