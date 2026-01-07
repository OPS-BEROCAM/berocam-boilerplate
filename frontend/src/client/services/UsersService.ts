/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { CuentaOut } from '../models/CuentaOut';
import type { Message } from '../models/Message';
import type { UpdatePassword } from '../models/UpdatePassword';
import type { UserCreate } from '../models/UserCreate';
import type { UserLanguageUpdate } from '../models/UserLanguageUpdate';
import type { UserPublic } from '../models/UserPublic';
import type { UserRegister } from '../models/UserRegister';
import type { UsersPublic } from '../models/UsersPublic';
import type { UserUpdate } from '../models/UserUpdate';
import type { UserUpdateMe } from '../models/UserUpdateMe';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class UsersService {
    /**
     * Read Users
     * Lista usuarios (según rol) con filtro de búsqueda:
     * - nombre / apellidos
     * - email
     * - teléfono de contacto
     * - canal_id en usuarios_canal (email/teléfono)
     * @param skip
     * @param limit
     * @param q Filtro por nombre, apellidos, email o teléfono
     * @returns UsersPublic Successful Response
     * @throws ApiError
     */
    public static usersReadUsers(
        skip?: number,
        limit: number = 100,
        q?: (string | null),
    ): CancelablePromise<UsersPublic> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/users/',
            query: {
                'skip': skip,
                'limit': limit,
                'q': q,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Create User
     * @param requestBody
     * @param sendEmail Si es false, no envía correo de bienvenida. Por defecto envía.
     * @returns UserPublic Successful Response
     * @throws ApiError
     */
    public static usersCreateUser(
        requestBody: UserCreate,
        sendEmail: boolean = true,
    ): CancelablePromise<UserPublic> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/users/',
            query: {
                'send_email': sendEmail,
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
     * Read User Me
     * @returns UserPublic Successful Response
     * @throws ApiError
     */
    public static usersReadUserMe(): CancelablePromise<UserPublic> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/users/me',
            errors: {
                404: `Not found`,
            },
        });
    }
    /**
     * Delete User Me
     * @returns Message Successful Response
     * @throws ApiError
     */
    public static usersDeleteUserMe(): CancelablePromise<Message> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/users/me',
            errors: {
                404: `Not found`,
            },
        });
    }
    /**
     * Update User Me
     * @param requestBody
     * @returns UserPublic Successful Response
     * @throws ApiError
     */
    public static usersUpdateUserMe(
        requestBody: UserUpdateMe,
    ): CancelablePromise<UserPublic> {
        return __request(OpenAPI, {
            method: 'PATCH',
            url: '/users/me',
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Update Password Me
     * @param requestBody
     * @returns Message Successful Response
     * @throws ApiError
     */
    public static usersUpdatePasswordMe(
        requestBody: UpdatePassword,
    ): CancelablePromise<Message> {
        return __request(OpenAPI, {
            method: 'PATCH',
            url: '/users/me/password',
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Update Language Me
     * @param requestBody
     * @returns UserPublic Successful Response
     * @throws ApiError
     */
    public static usersUpdateLanguageMe(
        requestBody: UserLanguageUpdate,
    ): CancelablePromise<UserPublic> {
        return __request(OpenAPI, {
            method: 'PATCH',
            url: '/users/me/language',
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Register User
     * @param requestBody
     * @returns UserPublic Successful Response
     * @throws ApiError
     */
    public static usersRegisterUser(
        requestBody: UserRegister,
    ): CancelablePromise<UserPublic> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/users/signup',
            body: requestBody,
            mediaType: 'application/json',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Read User By Id
     * @param userId
     * @returns UserPublic Successful Response
     * @throws ApiError
     */
    public static usersReadUserById(
        userId: string,
    ): CancelablePromise<UserPublic> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/users/{user_id}',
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
     * Update User
     * @param userId
     * @param requestBody
     * @returns UserPublic Successful Response
     * @throws ApiError
     */
    public static usersUpdateUser(
        userId: string,
        requestBody: UserUpdate,
    ): CancelablePromise<UserPublic> {
        return __request(OpenAPI, {
            method: 'PATCH',
            url: '/users/{user_id}',
            path: {
                'user_id': userId,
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
     * Delete User
     * @param userId
     * @returns Message Successful Response
     * @throws ApiError
     */
    public static usersDeleteUser(
        userId: string,
    ): CancelablePromise<Message> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/users/{user_id}',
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
     * Purge User And Related By Canal Id
     * Elimina un usuario y todos sus datos asociados resolviéndolo por canal_id
     * (primero UsuarioCanal en la empresa; si no existe, por email).
     * Orden: direcciones -> cuentas -> usuario_canal -> usuario.
     * @param canalId
     * @returns Message Successful Response
     * @throws ApiError
     */
    public static usersPurgeByCanalId(
        canalId: string,
    ): CancelablePromise<Message> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/users/purge/by-canal/{canal_id}',
            path: {
                'canal_id': canalId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Get Cuentas Por Usuario
     * @param userId
     * @returns CuentaOut Successful Response
     * @throws ApiError
     */
    public static usersGetCuentasPorUsuario(
        userId: string,
    ): CancelablePromise<Array<CuentaOut>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/users/{user_id}/cuentas',
            path: {
                'user_id': userId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
