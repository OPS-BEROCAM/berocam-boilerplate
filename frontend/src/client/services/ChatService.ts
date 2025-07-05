/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { Body_chat_send_question } from '../models/Body_chat_send_question';
import type { ChatMessageRead } from '../models/ChatMessageRead';
import type { ChatSessionRead } from '../models/ChatSessionRead';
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
     * @returns ChatSessionRead Successful Response
     * @throws ApiError
     */
    public static chatGetHistory(): CancelablePromise<Array<ChatSessionRead>> {
        return __request(OpenAPI, {
            method: 'GET',
            url: '/chat/history',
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
}
