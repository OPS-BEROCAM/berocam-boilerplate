from langchain.callbacks.base import BaseCallbackHandler

class PrintToolCb(BaseCallbackHandler):
    def on_tool_start(self, serialized, input_str, **kw):
        print(f"[CB] start {serialized.get('name')} input={input_str}", flush=True)
    def on_tool_end(self, output, **kw):
        print(f"[CB] end   output={output}", flush=True)