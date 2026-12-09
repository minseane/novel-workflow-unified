"""NWU Dual-W3 Adapters Registry (6 external adapters + agent_direct, 100% Python stdlib).

External GUI tools (AiNiee, LinguaGacha, GalTransl) are file-contract verified only
unless explicitly tested in their live GUI applications.
"""

from __future__ import annotations

import importlib
from typing import Any

EXTERNAL_ADAPTER_IDS: tuple[str, ...] = (
    "tbl",
    "ainiee",
    "linguagacha",
    "galtransl",
    "generic_csv_md",
    "custom",
)
ADAPTER_IDS: tuple[str, ...] = (*EXTERNAL_ADAPTER_IDS, "agent_direct")

_ADAPTER_MAP: dict[str, tuple[str, str]] = {
    "tbl": ("workflow.adapters.tbl", "TBLAdapter"),
    "ainiee": ("workflow.adapters.ainiee", "AiNieeAdapter"),
    "linguagacha": ("workflow.adapters.linguagacha", "LinguaGachaAdapter"),
    "galtransl": ("workflow.adapters.galtransl", "GalTranslAdapter"),
    "generic_csv_md": ("workflow.adapters.generic_csv_md", "GenericCsvMdAdapter"),
    "custom": ("workflow.adapters.custom", "CustomDeclarativeAdapter"),
    "agent_direct": ("workflow.adapters.agent_direct", "AgentDirectAdapter"),
}


def load_adapter(adapter_id: str) -> Any:
    """Load an NWU W3 adapter instance by its canonical adapter_id."""
    if adapter_id not in _ADAPTER_MAP:
        raise ValueError(f"Unsupported w3_adapter: {adapter_id!r} (allowed: {', '.join(ADAPTER_IDS)})")
    mod_name, cls_name = _ADAPTER_MAP[adapter_id]
    mod = importlib.import_module(mod_name)
    return getattr(mod, cls_name)()
