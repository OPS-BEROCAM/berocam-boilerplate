/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { Slot } from './Slot';
export type DisponibilidadResponse = {
    fecha: string;
    zona_id: string;
    slots: Array<Slot>;
    mejor_alternativa?: (Slot | null);
    avisos_dia?: Array<string>;
};

