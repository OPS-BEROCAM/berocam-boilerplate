/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
export type Body_chat_send_question = {
    message: string;
    file?: Blob;
    timezone?: string;
    mode?: Body_chat_send_question.mode;
    session_id?: (string | null);
};
export namespace Body_chat_send_question {
    export enum mode {
        STANDARD = 'standard',
        TEST = 'test',
    }
}

