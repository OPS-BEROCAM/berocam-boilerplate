import json
from typing import Any, Dict, Optional, Literal

from app.pricing_ast_v2.service_pricing_compiler import LLMClientProtocol   
from app.services.langfuse import build_langchain_config, build_langfuse_metadata
from app.utils.logger import logger
from app.services.llm import llm_strict_pricing, llm_pricing


class PricingLLMClient(LLMClientProtocol):
    """
    Cliente LLM específico para recompilar reglas de pricing.

    Contrato:
    - generate_json(prompt: str, model: Optional[str]) -> dict
    - Devuelve SIEMPRE un dict JSON ya parseado
    - Lanza ValueError si la salida no es JSON válido

    Modelos soportados (ejemplo):
    - model=None o "mini"   -> llm_summarizer
    - model="4o" o "strict" -> llm_strict
    - model="<deployment>"  -> se intenta usar directamente
    """

    def __init__(self, *, use_summarizer: bool = True):
        # Modelos ya existentes en tu app
        self.llm_mini = llm_pricing 
        self.llm_strict = llm_strict_pricing

    # ---------------------------------------------------------
    # API pública
    # ---------------------------------------------------------
    def generate_json(
        self,
        prompt: str,
        *,
        model: Optional[Literal["mini", "4o", "strict"] | str] = None,
    ) -> Dict[str, Any]:
        """
        Envía el prompt al LLM seleccionado y devuelve un dict JSON parseado.

        model:
        - None / "mini"      -> modelo barato (llm_summarizer)
        - "4o" / "strict"    -> modelo fuerte (llm_strict)
        - cualquier string   -> se interpreta como deployment/model explícito
        """

        llm = self._select_llm(model)

        logger.debug(
            "[PricingLLMClient] invoking model=%s prompt_snippet=%s",
            model or "mini",
            prompt[:300].replace("\n", " "),
        )

        # Llamada síncrona LangChain
        invoke_config = build_langchain_config(
            metadata=build_langfuse_metadata(
                tags=["pricing", "pricing_client"],
                metadata={"model_selector": model or "mini"},
            ),
            auto_langfuse=True,
        )
        ai_message = llm.invoke(prompt, config=invoke_config)

        content = getattr(ai_message, "content", ai_message)

        if not isinstance(content, str):
            # Reconstrucción defensiva si viene en bloques
            try:
                content = "".join(
                    block.get("text", "") if isinstance(block, dict) else str(block)
                    for block in content
                )
            except Exception:
                content = str(content)

        # Parsear JSON
        try:
            data = json.loads(content)
        except Exception as exc:
            snippet = content[:800].replace("\n", " ")
            logger.error(
                "[PricingLLMClient] invalid JSON from model=%s snippet=%s",
                model or "mini",
                snippet,
            )
            raise ValueError(
                f"Respuesta del LLM no es JSON válido. Fragmento: {snippet}"
            ) from exc

        if not isinstance(data, dict):
            raise ValueError(
                f"Se esperaba un objeto JSON (dict) y se recibió: {type(data)}"
            )

        return data

    # ---------------------------------------------------------
    # Internos
    # ---------------------------------------------------------
    def _select_llm(self, model: Optional[str]):
        """
        Selección centralizada del LLM.
        """
        if model is None or model == "mini":
            return self.llm_mini

        if model in ("4o", "strict"):
            return self.llm_strict

        # Caso avanzado: deployment explícito
        # Si pasas model="gpt-4o-deploy", intentamos clonar el strict con ese deployment
        try:
            return self._clone_llm_with_deployment(self.llm_strict, model)
        except Exception:
            logger.warning(
                "[PricingLLMClient] unknown model '%s', fallback to strict",
                model,
            )
            return self.llm_strict

    def _clone_llm_with_deployment(self, base_llm, deployment_name: str):
        """
        Intenta clonar un AzureChatOpenAI cambiando solo el deployment.
        Funciona si usas LangChain + AzureChatOpenAI.
        """
        cls = base_llm.__class__
        kwargs = getattr(base_llm, "kwargs", {}).copy()

        # Nombres habituales en AzureChatOpenAI
        for key in ("azure_deployment", "deployment_name", "deployment"):
            if key in kwargs:
                kwargs[key] = deployment_name
                break
        else:
            # Si no encontramos la clave, lo forzamos
            kwargs["azure_deployment"] = deployment_name

        return cls(**kwargs)
