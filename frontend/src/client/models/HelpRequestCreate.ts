/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
export type HelpRequestCreate = {
    session_id?: (string | null);
    user_id?: (string | null);
    summary: string;
    kind: HelpRequestCreate.kind;
    empresa_id: string;
};
export namespace HelpRequestCreate {
    export enum kind {
        USER_REQUEST = 'user_request',
        BOT_ISSUE = 'bot_issue',
        NOTIFICATION = 'notification',
    }
}

