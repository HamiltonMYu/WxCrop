from __future__ import annotations

import sys
import types
from pathlib import Path

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


class _DummySentenceTransformer:
    def __init__(self, *_args, **_kwargs):
        pass

    def encode(self, texts, **_kwargs):
        if isinstance(texts, str):
            texts = [texts]
        return np.array([[0.1, 0.2, 0.3] for _ in texts], dtype=np.float32)


class _DummySession:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def run(self, *_args, **_kwargs):
        class _Result:
            def data(self):
                return []

        return _Result()


class _DummyDriver:
    def session(self, **_kwargs):
        return _DummySession()

    def close(self):
        return None


class _DummyGraphDatabase:
    @staticmethod
    def driver(*_args, **_kwargs):
        return _DummyDriver()


sentence_transformers_mod = types.ModuleType("sentence_transformers")
sentence_transformers_mod.SentenceTransformer = _DummySentenceTransformer
sys.modules.setdefault("sentence_transformers", sentence_transformers_mod)

neo4j_mod = types.ModuleType("neo4j")
neo4j_mod.GraphDatabase = _DummyGraphDatabase
sys.modules.setdefault("neo4j", neo4j_mod)
