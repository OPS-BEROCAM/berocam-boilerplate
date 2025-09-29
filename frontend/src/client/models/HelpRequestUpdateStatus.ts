/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
export type HelpRequestUpdateStatus = {
    status: HelpRequestUpdateStatus.status;
    closed_by_id?: (string | null);
    closed_at?: (string | null);
};
export namespace HelpRequestUpdateStatus {
    export enum status {
        PENDING = 'pending',
        IN_PROGRESS = 'in_progress',
        CLOSED = 'closed',
    }
}

