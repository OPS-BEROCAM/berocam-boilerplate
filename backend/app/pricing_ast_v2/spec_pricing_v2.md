# Especificación del sistema de pricing (v2) basado en AST + parámetros por servicio

[RESUMEN]
- FASE 1: Ruta HTTP de catálogo `/api/empresas/{empresa_id}/servicios/{servicio_id}/rebuild_pricing` que:
  - recompila fórmulas AST a nivel de `OpcionServicio` (campo `pricing_formula_ast`),
  - recompila especificación de parámetros de tarificación a nivel de `Servicio` (campo `pricing_params`).
- FASE 2: Tools para el LLM:
  - `get_pricing_params_tool` (lee `Servicio.pricing_params`),
  - `crear_cotizacion_tool` (calcula precios usando AST de opciones, crea cotización y devuelve resumen).

El resto de detalles está documentado en el propio código y comentarios de los módulos.
