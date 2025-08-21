/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { Body_media_media_upload } from '../models/Body_media_media_upload';
import type { Body_media_media_upload_echo } from '../models/Body_media_media_upload_echo';
import type { UploadResponse } from '../models/UploadResponse';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class MediaService {
    /**
     * Sube un archivo en streaming y devuelve su blob_name
     * Sube un archivo al storage con namespacing por tenant:
     *
     * - **is_logo=true** → `tenants/<empresa_id>/logos/logo.<ext>` (sobrescribe)
     * - **is_logo=false** (default) → `tenants/<empresa_id>/files/YYYY/MM/<slug>_<fecha>_<uuid8>.<ext>`
     * - **blob_name** informado → se usa tal cual (omite convención)
     * @param formData
     * @returns UploadResponse Successful Response
     * @throws ApiError
     */
    public static mediaMediaUpload(
        formData: Body_media_media_upload,
    ): CancelablePromise<UploadResponse> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/media/upload',
            formData: formData,
            mediaType: 'multipart/form-data',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Media Upload Echo
     * @param formData
     * @returns any Successful Response
     * @throws ApiError
     */
    public static mediaMediaUploadEcho(
        formData: Body_media_media_upload_echo,
    ): CancelablePromise<any> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/media/upload-echo',
            formData: formData,
            mediaType: 'multipart/form-data',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Devuelve el binario (proxy) listo para usar en img/src o descargas
     * Lectura pública (sin auth). Aún así, **validamos tenant** por prefijo.
     * En el front, usa `encodeURIComponent(blob_name)`.
     * @param blobPath Ruta lógica guardada en BD (URL-encoded)
     * @returns any Successful Response
     * @throws ApiError
     */
    public static mediaMediaGet(
        blobPath: string,
    ): CancelablePromise<any> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/media/file/{blob_path}',
            path: {
                'blob_path': blobPath,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Devuelve el binario (proxy) SOLO si hay login y el blob pertenece al tenant
     * Igual que /media/file pero REQUIERE autenticación.
     * Útil para documentos privados del tenant.
     * @param blobPath Ruta lógica guardada en BD (URL-encoded)
     * @returns any Successful Response
     * @throws ApiError
     */
    public static mediaMediaGetSecure(
        blobPath: string,
    ): CancelablePromise<any> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/media/secure/{blob_path}',
            path: {
                'blob_path': blobPath,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Borra un blob del tenant actual (requiere login y pertenencia)
     * Borra un blob del tenant. Idempotente: si no existe, responde 204 igualmente.
     * @param blobPath Ruta lógica guardada en BD (URL-encoded)
     * @returns void
     * @throws ApiError
     */
    public static mediaMediaDelete(
        blobPath: string,
    ): CancelablePromise<void> {
        return __request(OpenAPI, {
            method: 'DELETE',
            url: '/media/{blob_path}',
            path: {
                'blob_path': blobPath,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
