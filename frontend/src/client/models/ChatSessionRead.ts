/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { ChatMessageRead } from './ChatMessageRead';
export type ChatSessionRead = {
    id: string;
    empresa_id: string;
    canal: string;
    canal_id: string;
    canal_confirmado: boolean;
    user_id: (string | null);
    created_at: string;
    messages?: Array<ChatMessageRead>;
};

