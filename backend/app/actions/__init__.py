import json

def ejecutar_accion_desde_json(json_llm: str) -> str:
    try:
        data = json.loads(json_llm)
        accion = data.get("action")
        params = data.get("params", {})
        mensaje = data.get("mensaje", "")
        print(f"Ejecutando acción: {accion} con parámetros: {params} y mensaje : {mensaje}")
        if accion == "obtener_datos_cliente":
            resultado = obtener_datos_cliente(**params)
        elif accion == "saludar":
            resultado = "¡Hola! ¿Cómo puedo ayudarte hoy?"
        else:
            resultado = f"Acción '{accion}' no reconocida."

        return f"{mensaje}\n\nResultado: {resultado}"
    except Exception as e:
        return f"Error interpretando o ejecutando la acción: {str(e)}"

def obtener_datos_cliente(cliente_id: int) -> str:
    return f"Datos simulados del cliente {cliente_id}: Nombre: Juan Pérez, Estado: Activo"