from collections import Counter
import logging

def log_messages_types(log :  logging,state):
    _counts = Counter(getattr(m, "type", "?") for m in state.get("messages", []))
    log.info("Mensajes por tipo: system=%d human=%d ai=%d tool=%d otros=%d",
            _counts.get("system", 0), _counts.get("human", 0), _counts.get("ai", 0),
            _counts.get("tool", 0), sum(_counts.values()) - sum(_counts.get(k,0) for k in ("system","human","ai","tool")))