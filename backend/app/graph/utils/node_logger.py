# app/graph/runners.py
from __future__ import annotations
 
from sqlalchemy.orm import Session
from langchain_core.messages import SystemMessage, HumanMessage
from langchain.callbacks.base import BaseCallbackHandler
 
import logging

log = logging.getLogger("app.graph")

class NodeLogHandler(BaseCallbackHandler):
    def __init__(self):
        self._names = {}   # run_id -> name

    # Helpers para ser tolerantes con firmas distintas
    def _get_run_id(self, *a, **kw):
        return kw.get("run_id") or (a[2] if len(a) > 2 else None)

    def _get_name_on_start(self, *a, **kw):
        # v0.3 suele pasar 'name' por kw; v0.2 trae 'serialized' en a[0]
        name = kw.get("name")
        if not name and a:
            serialized = kw.get("serialized") or a[0] if isinstance(a[0], dict) else None
            # serialized = {'name': 'strip', 'id': ['lc', 'chain', ...], ...}
            if isinstance(serialized, dict):
                name = serialized.get("name")
        return name

    def on_chain_start(self, *a, **kw):
        run_id = self._get_run_id(*a, **kw)
        name = self._get_name_on_start(*a, **kw)
        if run_id and name:
            self._names[run_id] = name
            log.info(f"> Entering {name} ...")
        elif name:
            log.info(f"> Entering {name} ...")
        else:
            log.info("> Entering chain ...")

    def on_chain_end(self, *a, **kw):
        run_id = self._get_run_id(*a, **kw)
        name = self._names.pop(run_id, None) if run_id else None
        if name:
            log.info(f"> Finished {name}.")
        else:
            # fallback si no tenemos name
            log.info("> Finished chain.")

    def on_chain_error(self, *a, **kw):
        run_id = self._get_run_id(*a, **kw)
        name = self._names.pop(run_id, None) if run_id else None
        err = kw.get("error") or (a[1] if len(a) > 1 else None)
        prefix = f"✗ Error en {name}" if name else "✗ Error en chain"
        log.exception(f"{prefix}: {err}")


