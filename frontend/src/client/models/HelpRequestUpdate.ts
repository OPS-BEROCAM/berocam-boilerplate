/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
export type HelpRequestUpdate = {
    summary?: (string | null);
    comments?: (string | null);
    kind?: ('user_request' | 'bot_issue' | 'notification' | null);
    status?: ('pending' | 'in_progress' | 'closed' | null);
    user_id?: (string | null);
    updated_by_id?: (string | null);
    last_updated_at?: (string | null);
};

