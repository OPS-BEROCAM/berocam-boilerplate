/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { CanalAcceso } from '../models/CanalAcceso';
import type { UsuarioCanalCreate } from '../models/UsuarioCanalCreate';
import type { UsuarioCanalRead } from '../models/UsuarioCanalRead';
import type { UsuarioCanalUpdate } from '../models/UsuarioCanalUpdate';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class UsuarioCanalService {
    /**
     * Listar canales de usuario en la empresa
     * @returns UsuarioCanalRead Successful Response
     * @throws ApiError
     */
    public static usuarioCanalListarCanalesEmpresa(): CancelablePromise<Array<UsuarioCanalRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/canales/',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Crear Canal
     * @param requestBody
     * @returns UsuarioCanalRead Successful Response
     * @throws ApiError
     */
    public static usuarioCanalCrearCanal(
        requestBody: UsuarioCanalCreate,
    ): CancelablePromise<UsuarioCanalRead> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/canales/',
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Listar Canales Usuario
     * @param userId
     * @returns UsuarioCanalRead Successful Response
     * @throws ApiError
     */
    public static usuarioCanalListarCanalesUsuario(
        userId: string,
    ): CancelablePromise<Array<UsuarioCanalRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/canales/usuario/{user_id}',
            path: {
                'user_id': userId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Resolver Usuario Por Canal
     * @param xCanal
     * @param xCanalId
     * @returns UsuarioCanalRead Successful Response
     * @throws ApiError
     */
    public static usuarioCanalResolverUsuarioPorCanal(
        xCanal: CanalAcceso,
        xCanalId: string,
    ): CancelablePromise<UsuarioCanalRead> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/canales/resolver',
            headers: {
                'X-Canal': xCanal,
                'X-Canal-Id': xCanalId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Obtener Canal
     * @param id
     * @returns UsuarioCanalRead Successful Response
     * @throws ApiError
     */
    public static usuarioCanalObtenerCanal(
        id: string,
    ): CancelablePromise<UsuarioCanalRead> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/canales/{id}',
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
     * Actualizar Canal
     * @param id
     * @param requestBody
     * @returns UsuarioCanalRead Successful Response
     * @throws ApiError
     */
    public static usuarioCanalActualizarCanal(
        id: string,
        requestBody: UsuarioCanalUpdate,
    ): CancelablePromise<UsuarioCanalRead> {
        return __request(OpenAPI, {
            method: 'PUT',
            url: '/canales/{id}',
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
     * Eliminar Canal
     * @param id
     * @returns UsuarioCanalRead Successful Response
     * @throws ApiError
     */
    public static usuarioCanalEliminarCanal(
        id: string,
    ): CancelablePromise<UsuarioCanalRead> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/canales/{id}',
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
