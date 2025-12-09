# app/services/llm_pricing_client.py
from __future__ import annotations

import json
from typing import Any, Dict

from app.pricing_ast_v2.service_pricing_compiler import LLMClientProtocol
from app.services.llm import llm_summarizer, llm  # por si quieres alternar


class PricingLLMClient(LLMClientProtocol):
    """
    Cliente LLM específico para recompilar reglas de pricing.

    Implementa generate_json(prompt: str) -> dict, devolviendo SIEMPRE
    un JSON ya parseado (dict) que encaje con los modelos PricingFormulaAST
    y PricingParams.

    Internamente usa AzureChatOpenAI vía LangChain (llm_summarizer), con temperatura 0.
    """

    def __init__(self, *, use_summarizer: bool = True):
        # Puedes cambiar a llm si quieres otro modelo/config
        self.llm = llm_summarizer if use_summarizer else llm

    def generate_json(self, prompt: str) -> Dict[str, Any]:
        """
        Envía el prompt al LLM y devuelve un dict con el JSON de respuesta.

        Se apoya en que el prompt ya insiste en:
        "Devuelve EXCLUSIVAMENTE un JSON con este formato (sin texto adicional)".
        """
        # Llamada síncrona estándar de LangChain
        ai_message = self.llm.invoke(prompt)

        # En AzureChatOpenAI (LangChain) el contenido suele ser un string plano.
        content = getattr(ai_message, "content", ai_message)

        if not isinstance(content, str):
            # Por si en alguna versión el content viniera segmentado (lista de bloques),
            # intentamos reconstruirlo a texto.
            try:
                content = "".join(
                    block.get("text", "") if isinstance(block, dict) else str(block)
                    for block in content
                )
            except Exception:
                content = str(content)

        # Parsear a JSON
        try:
            data = json.loads(content)
        except Exception as exc:
            # Log útil en desarrollo; en producción podrías loggear y relanzar
            snippet = content[:500].replace("\n", " ")
            raise ValueError(
                f"Respuesta del LLM no es un JSON válido. Fragmento: {snippet}"
            ) from exc

        if not isinstance(data, dict):
            raise ValueError(
                f"Se esperaba un objeto JSON (dict) y se recibió: {type(data)}"
            )

        return data
