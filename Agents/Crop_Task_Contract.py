"""Request-local task memory owned by the host, separate from mutable evidence.

The digest identifies a fixed interpretation; it does not prove that interpretation
matches arbitrary natural language. New user turns receive a new contract.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import hashlib
import json


@dataclass(frozen=True)
class FrozenTaskContract(Mapping):
    _document: str

    @classmethod
    def freeze(cls, spec, messages, source, map_state=None):
        document = {"schema": "crop-task-contract/v1", "question_spec": dict(spec),
                    "conversation": messages, "source": source, "initial_map_state": map_state}
        return cls(json.dumps(document, sort_keys=True, ensure_ascii=False,
                              separators=(",", ":"), allow_nan=False))

    @property
    def contract_id(self):
        return hashlib.sha256(self._document.encode()).hexdigest()

    def snapshot(self):
        # Fresh copies ensure neither a caller nor a nested-list edit changes memory.
        return json.loads(self._document)

    @property
    def source(self):
        return self.snapshot()["source"]

    def __getitem__(self, key):
        return self.snapshot()["question_spec"][key]

    def __iter__(self):
        return iter(self.snapshot()["question_spec"])

    def __len__(self):
        return len(self.snapshot()["question_spec"])

    def metadata(self):
        return {"task_contract_id": self.contract_id,
                "task_contract_version": "crop-task-contract/v1",
                "planning_status": self.get("planning_status", "ready"),
                "schema_semantic_status": self.get("semantic_audit", {}).get("status", "not_checked"),
                "complete_nl_verification": False}
