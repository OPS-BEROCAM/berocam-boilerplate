/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { Body_chat_send_question } from '../models/Body_chat_send_question';
import type { ChatMessageRead } from '../models/ChatMessageRead';
import type { ChatSessionRead } from '../models/ChatSessionRead';
import type { UnifiedSessionResponse } from '../models/UnifiedSessionResponse';
import type { CancelablePromise } from '../core/CancelablePromise';
import { OpenAPI } from '../core/OpenAPI';
import { request as __request } from '../core/request';
export class ChatService {
    /**
     * Send Question
     * @param formData
     * @returns ChatMessageRead Successful Response
     * @throws ApiError
     */
    public static chatSendQuestion(
        formData: Body_chat_send_question,
    ): CancelablePromise<ChatMessageRead> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/chat/send',
            formData: formData,
            mediaType: 'multipart/form-data',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Get History
     * if not current_user:
     * raise HTTPException(status_code=403, detail="Autenticación requerida para ver el historial")
     * sessions = get_user_history(db, user_id=current_user.id)
     * return [ChatSessionRead.model_validate(s) for s in sessions]
     * @param sessionId
     * @returns ChatSessionRead Successful Response
     * @throws ApiError
     */
    public static chatGetHistory(
        sessionId?: (string | null),
    ): CancelablePromise<Array<ChatSessionRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/chat/history',
            query: {
                'session_id': sessionId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Listar Sesiones Por Usuario
     * @param userId Usuario dueño de las sesiones
     * @returns ChatSessionRead Successful Response
     * @throws ApiError
     */
    public static chatListarSesionesPorUsuario(
        userId: string,
    ): CancelablePromise<Array<ChatSessionRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/chat/sesiones',
            query: {
                'user_id': userId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Listar Mensajes De Sesion
     * @param sesionId
     * @returns ChatMessageRead Successful Response
     * @throws ApiError
     */
    public static chatListarMensajesDeSesion(
        sesionId: string,
    ): CancelablePromise<Array<ChatMessageRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/chat/sesiones/{sesion_id}/mensajes',
            path: {
                'sesion_id': sesionId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Get Current Session History
     * @param canal
     * @param canalId
     * @returns ChatMessageRead Successful Response
     * @throws ApiError
     */
    public static chatGetCurrentSessionHistory(
        canal: string,
        canalId: string,
    ): CancelablePromise<Array<ChatMessageRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/chat/current-session',
            query: {
                'canal': canal,
                'canal_id': canalId,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Verify Meta Webhook
     * @returns any Successful Response
     * @throws ApiError
     */
    public static chatVerifyMetaWebhook(): CancelablePromise<any> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/chat/meta/webhook',
            errors: {
                404: `Not found`,
            },
        });
    }
    /**
     * Meta Webhook
     * Webhook universal para mensajes entrantes desde WhatsApp, Messenger o Instagram.
     * - Detecta el canal según el campo 'messaging_product'.
     * - Procesa el mensaje con 'procesar_mensaje_chat'.
     * - Devuelve una respuesta automática con 'send_meta_message'.
     * - ADAPTADO: también procesa eventos de estado ('statuses') de WhatsApp.
     * @returns any Successful Response
     * @throws ApiError
     */
    public static chatMetaWebhook(): CancelablePromise<any> {
        return __request(OpenAPI, {
            method: 'POST',
            url: '/chat/meta/webhook',
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
    /**
     * Listar Sesiones Unificadas
     * Endpoint de monitorización de sesiones unificadas.
     * Gestiona parámetros de consulta y delega la operación de negocio en el servicio.
     * @param userQ nombre/apellidos/canal_id/user_id/sesion_id
     * @param canal web/whatsapp/voz/email/...; 'all' para todos
     * @param from
     * @param to
     * @param skip
     * @param limit
     * @param order
     * @returns UnifiedSessionResponse Successful Response
     * @throws ApiError
     */
    public static chatListarSesionesUnificadas(
        userQ?: (string | null),
        canal?: (string | null),
        from?: (string | null),
        to?: (string | null),
        skip?: number,
        limit: number = 50,
        order: 'asc' | 'desc' = 'desc',
    ): CancelablePromise<UnifiedSessionResponse> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/chat/sesiones/unificadas',
            query: {
                'user_q': userQ,
                'canal': canal,
                'from': from,
                'to': to,
                'skip': skip,
                'limit': limit,
                'order': order,
            },
            errors: {
                404: `Not found`,
                422: `Validation Error`,
            },
        });
    }
}
