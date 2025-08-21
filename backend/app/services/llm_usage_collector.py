from __future__ import annotations

from typing import Optional, List, Any
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult

# Fallback aproximado si el proveedor no reporta usage
try:
    import tiktoken
    def _enc_for(model: Optional[str]) -> Any:
        try:
            return tiktoken.get_encoding("o200k_base")  # bueno para GPT-4o/mini
        except Exception:
            return tiktoken.get_encoding("cl100k_base")
    def _tok_count(model: Optional[str], text: str) -> int:
        try:
            return len(_enc_for(model).encode(text or ""))
        except Exception:
            return 0
except Exception:
    tiktoken = None
    def _tok_count(model: Optional[str], text: str) -> int:
        return 0

class UsageTokenCollector(BaseCallbackHandler):
    """
    Cuenta tokens y captura nombre de modelo con LangChain (Chat/LLM).
    - Lee llm_output['token_usage'] cuando existe (OpenAI/Azure/Gemini/Claude via LC).
    - Si no existe, estima tokens con tiktoken usando textos de entrada/salida.
    - Captura model_name desde serialized (start) y desde llm_output (end).
    - No mide latencia.
    """
    def __init__(self):
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.total_tokens = 0
        self.model_name: Optional[str] = None
        self.calls = 0
        self._inputs_text: List[str] = []
        self._outputs_text: List[str] = []

    def reset(self):
        self.__init__()

    # Capturamos entradas (para fallback) y el modelo desde serialized.kwargs
    def on_chat_model_start(self, serialized, messages, **kwargs):
        # 1) Guardar inputs para fallback
        try:
            flat: List[str] = []
            for batch in messages or []:     # List[List[BaseMessage]]
                for m in batch:
                    c = getattr(m, "content", "")
                    flat.append(c if isinstance(c, str) else str(c))
            if flat:
                self._inputs_text.append("\n".join(flat))
        except Exception:
            pass

        # 2) Intentar extraer el modelo del serialized/kwargs
        try:
            # serialized suele ser un dict con "name" y/o "kwargs"
            kw = {}
            if isinstance(serialized, dict):
                kw = serialized.get("kwargs") or {}
                # algunos wrappers lo exponen en "name"
                if not self.model_name:
                    self.model_name = serialized.get("name") or self.model_name

            # nombres comunes según wrapper/proveedor
            for key in ("model_name", "model", "deployment_name", "azure_deployment"):
                val = kw.get(key)
                if val:
                    self.model_name = str(val)
                    break
        except Exception:
            pass

    def _acc(self, result: LLMResult):
        llm_out = getattr(result, "llm_output", {}) or {}
        tu = llm_out.get("token_usage") or {}

        pt = tu.get("prompt_tokens") or tu.get("input_tokens")
        ct = tu.get("completion_tokens") or tu.get("output_tokens")
        tt = tu.get("total_tokens")
        if tt is None and (pt is not None or ct is not None):
            tt = (pt or 0) + (ct or 0)

        if pt is not None or ct is not None or tt is not None:
            # usage real del proveedor
            try:
                self.prompt_tokens += int(pt or 0)
                self.completion_tokens += int(ct or 0)
                self.total_tokens += int(tt or 0)
            except Exception:
                pass
        else:
            # fallback: contar tokens de entrada/salida
            try:
                gens = result.generations or []  # List[List[Generation]]
                for g in gens:
                    for cand in g:
                        msg = getattr(cand, "message", None)
                        if msg is not None:
                            c = getattr(msg, "content", "")
                            self._outputs_text.append(c if isinstance(c, str) else str(c))
                        else:
                            txt = getattr(cand, "text", "") or ""
                            if txt:
                                self._outputs_text.append(txt)
            except Exception:
                pass

            in_text = "\n".join(self._inputs_text) if self._inputs_text else ""
            out_text = "\n".join(self._outputs_text) if self._outputs_text else ""
            if tiktoken is not None:
                pt_est = _tok_count(self.model_name, in_text)
                ct_est = _tok_count(self.model_name, out_text)
            else:
                pt_est = ct_est = 0
            self.prompt_tokens += pt_est
            self.completion_tokens += ct_est
            self.total_tokens += (pt_est + ct_est)

        # capturar modelo también en el end si viene
        self.model_name = (
            llm_out.get("model_name")
            or llm_out.get("model")
            or self.model_name
        )

        self.calls += 1

    # ChatModels (ChatOpenAI/AzureChatOpenAI)
    def on_chat_model_end(self, result: LLMResult, **kwargs):
        self._acc(result)

    # LLMs base
    def on_llm_end(self, result: LLMResult, **kwargs):
        self._acc(result)
    