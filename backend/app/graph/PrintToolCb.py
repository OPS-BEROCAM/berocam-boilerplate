from langchain.callbacks.base import BaseCallbackHandler
from app.utils.logger import logger
class PrintToolCb(BaseCallbackHandler):
    def on_tool_start(self, serialized, input_str, **kw):
        logger.info(f"[EXE] start {serialized.get('name')} input={input_str}")
    def on_tool_end(self, output, **kw):
        logger.info(f"[EXE] end   output={output}")