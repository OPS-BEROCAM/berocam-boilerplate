/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
export type HelpRequestUpdate = {
    summary?: (string | null);
    kind?: ('user_request' | 'bot_issue' | null);
    status?: ('pending' | 'in_progress' | 'closed' | null);
    user_id?: (string | null);
    closed_by_id?: (string | null);
    closed_at?: (string | null);
};

