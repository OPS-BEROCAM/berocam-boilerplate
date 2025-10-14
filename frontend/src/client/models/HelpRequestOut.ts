/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
export type HelpRequestOut = {
    id: string;
    session_id: string;
    empresa_id: string;
    user_id?: (string | null);
    summary: string;
    comments?: (string | null);
    kind: HelpRequestOut.kind;
    status: HelpRequestOut.status;
    created_at: string;
    last_updatet_at?: (string | null);
    updated_by_id?: (string | null);
};
export namespace HelpRequestOut {
    export enum kind {
        USER_REQUEST = 'user_request',
        BOT_ISSUE = 'bot_issue',
        NOTIFICATION = 'notification',
    }
    export enum status {
        PENDING = 'pending',
        IN_PROGRESS = 'in_progress',
        CLOSED = 'closed',
    }
}

