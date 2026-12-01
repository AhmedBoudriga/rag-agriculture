"""Modes de recherche : BM25, embeddings E5, fusions hybrides.

Tous exposent .scores(question) -> np.ndarray (un score par passage, dans l'ordre de passages.jsonl).
"""
import hashlib
import re
from pathlib import Path

import numpy as np
from rank_bm25 import BM25Okapi

from src.evaluation.find import plie

RE_PLAIN = re.compile(r"[\w\u064B-\u0652\u0670]+")   # diacritiques arabes gardés dans le mot
RE_FOLD = re.compile(r"\w+")


def tokenise(texte, mode):
    """plain : minuscules, accents et diacritiques arabes conservés, mots vides conservés.
    fold  : accents français et diacritiques arabes retirés (alef أ/إ/آ -> ا), œ -> oe."""
    if mode == "fold":
        return RE_FOLD.findall(plie(texte))
    return RE_PLAIN.findall(texte.lower())


class BM25Index:
    def __init__(self, passages, mode="plain", k1=1.5, b=0.75):
        self.mode = mode
        self.bm25 = BM25Okapi([tokenise(p["text"], mode) for p in passages], k1=k1, b=b)

    def scores(self, question):
        return np.asarray(self.bm25.get_scores(tokenise(question, self.mode)), dtype=float)


class DenseIndex:
    """Embeddings E5 (préfixes « query: » / « passage: » obligatoires), cosinus.
    Les vecteurs des passages sont mis en cache (data/processed)."""

    def __init__(self, passages, model_name, cache_dir="data/processed", encoder=None, batch_size=32):
        self.model_name, self.batch_size, self._encoder, self._model = model_name, batch_size, encoder, None
        textes = ["passage: " + p["text"] for p in passages]
        cle = hashlib.sha256((model_name + "\n".join(textes)).encode("utf-8")).hexdigest()[:12]
        cache = Path(cache_dir) / f"emb_{model_name.split('/')[-1]}_{cle}.npy"
        if cache.exists():
            self.E = np.load(cache)
        else:
            self.E = self._encode(textes)
            Path(cache_dir).mkdir(parents=True, exist_ok=True)
            np.save(cache, self.E)

    def _encode(self, textes):
        if self._encoder is not None:
            return np.asarray(self._encoder(textes), dtype=np.float32)
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name)
        return self._model.encode(textes, batch_size=self.batch_size, normalize_embeddings=True,
                                  show_progress_bar=len(textes) > 50).astype(np.float32)

    def scores(self, question):
        return self.E @ self._encode(["query: " + question])[0]


def classement(scores, k=100):
    """Indices des k meilleurs passages (égalités : ordre d'origine, déterministe)."""
    return np.lexsort((np.arange(len(scores)), -scores))[:k]


class HybridRRF:
    """Reciprocal Rank Fusion : score = somme 1 / (k + rang) sur les deux classements."""

    def __init__(self, a, b, k=60):
        self.a, self.b, self.k = a, b, k

    def scores(self, question):
        s = None
        for idx in (self.a, self.b):
            sc = idx.scores(question)
            rang = np.empty(len(sc))
            rang[np.lexsort((np.arange(len(sc)), -sc))] = np.arange(1, len(sc) + 1)
            s = 1.0 / (self.k + rang) if s is None else s + 1.0 / (self.k + rang)
        return s


class HybridPondere:
    """Fusion de scores : alpha * dense normalisé + (1 - alpha) * BM25 normalisé (min-max)."""

    def __init__(self, bm25, dense, alpha=0.5):
        self.bm25, self.dense, self.alpha = bm25, dense, alpha

    @staticmethod
    def _norm(x):
        d = x.max() - x.min()
        return (x - x.min()) / d if d > 0 else np.zeros_like(x)

    def scores(self, question):
        return self.alpha * self._norm(self.dense.scores(question)) + \
            (1 - self.alpha) * self._norm(self.bm25.scores(question))