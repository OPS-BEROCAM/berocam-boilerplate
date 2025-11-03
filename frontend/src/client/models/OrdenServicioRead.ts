/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { ClienteOut } from './ClienteOut';
import type { DetalleOrdenServicioRead } from './DetalleOrdenServicioRead';
import type { DireccionClienteRead } from './DireccionClienteRead';
import type { EstadoOrden } from './EstadoOrden';
export type OrdenServicioRead = {
    cliente_id: string;
    direccion_id: string;
    /**
     * Indicaciones del usuario para el servicio. Puede ser una cadena vacía si el usuario no añadió nada.
     */
    observaciones?: (string | null);
    /**
     * Método de pago elegido por el cliente (ej. efectivo, tarjeta, transferencia, bizum, etc.).
     */
    metodo_pago?: (string | null);
    /**
     * Resumen de confirmación que genera el LLM y se lee al usuario antes de crear la orden.
     */
    resumen?: (string | null);
    /**
     * Cotización o razonamiento de precios generado por el LLM, explicando cómo se calcula el importe.
     */
    cotizacion?: (string | null);
    codigo?: (string | null);
    id: string;
    estado: EstadoOrden;
    user_id: string;
    empresa_id: string;
    fecha_creacion: string;
    cliente?: (ClienteOut | null);
    direccion?: (DireccionClienteRead | null);
    detalles?: Array<DetalleOrdenServicioRead>;
};

