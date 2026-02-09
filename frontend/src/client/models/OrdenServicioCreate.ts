/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { DetalleOrdenServicioCreate } from './DetalleOrdenServicioCreate';
import type { MetodoPago } from './MetodoPago';
export type OrdenServicioCreate = {
    cuenta_id: string;
    direccion_id: string;
    /**
     * Indicaciones del usuario para el servicio. Puede ser una cadena vacía si el usuario no añadió nada.
     */
    observaciones?: (string | null);
    /**
     * Método de pago elegido por la cuenta/usuario. Valores válidos: efectivo, tarjeta, transferencia.
     */
    metodo_pago: MetodoPago;
    /**
     * Resumen de confirmación que genera el LLM y se lee al usuario antes de crear la orden.
     */
    resumen?: (string | null);
    /**
     * Cotización o razonamiento de precios generado por el LLM, explicando cómo se calcula el importe.
     */
    cotizacion?: (string | null);
    codigo?: (string | null);
    fecha: string;
    hora_inicio: string;
    zona_id: string;
    detalles: Array<DetalleOrdenServicioCreate>;
};

