/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
/**
 * Esquema de lectura de mensaje.
 * - Nuevos campos se marcan como opcionales para no romper versiones antiguas.
 */
export type ChatMessageRead = {
    id: string;
    session_id: string;
    content: string;
    is_user: boolean;
    created_at: string;
    role?: (string | null);
    turn_index?: (number | null);
    message_seq?: (number | null);
    channel?: (string | null);
    provider_msg_id?: (string | null);
    model_name?: (string | null);
    prompt_tokens?: (number | null);
    completion_tokens?: (number | null);
    total_tokens?: (number | null);
    latency_ms?: (number | null);
    meta_json?: (Record<string, any> | null);
};

