from collections import Counter
import logging
from app.utils.logger import logger

def log_messages_types(state):
    _counts = Counter(getattr(m, "type", "?") for m in state.get("messages", []))
    logger.info("Mensajes por tipo: system=%d human=%d ai=%d tool=%d otros=%d",
            _counts.get("system", 0), _counts.get("human", 0), _counts.get("ai", 0),
            _counts.get("tool", 0), sum(_counts.values()) - sum(_counts.get(k,0) for k in ("system","human","ai","tool")))