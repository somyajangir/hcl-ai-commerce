"""Turn text into a vector (a list of numbers) so we can measure similarity of MEANING.

MAIN model : all-MiniLM-L6-v2 (384 numbers per text), run locally through `fastembed` (ONNX, no GPU, no API key).
             It is downloaded once (~90 MB) into backend/.model_cache and then works offline.
             It understands synonyms: "return a laptop" is close to "send back unopened devices".
FALLBACK   : if the model cannot be loaded (no internet on first run, library missing), we use a small
             "hashed bag of words" so the app still works. Its scores are lower, so thresholds in ai_b.py
             are chosen per model (see THRESHOLDS).

The rest of the code only calls embed_many() / embed() / cosine_scores(), so the model can be swapped in one place.
"""
import math
import re
import zlib
from pathlib import Path

import numpy as np

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
CACHE_DIR = Path(__file__).resolve().parents[2] / ".model_cache"

_model = None            # loaded lazily on first use (loading takes ~1 second)
_model_failed = False    # remember a failed load so we do not retry on every call
HASH_DIM = 2048
STOP = set("""a an the of to in on for and or is are was were be been it this that with as at by from if then than
what which who how do does can i we you my our your their will would should may must not no any all about""".split())


def _get_model():
    global _model, _model_failed
    if _model is None and not _model_failed:
        try:
            from fastembed import TextEmbedding
            _model = TextEmbedding(MODEL_NAME, cache_dir=str(CACHE_DIR))
        except Exception:                                  # missing library / no internet on first run
            _model_failed = True
    return _model


def active_model() -> str:
    """Name of the embedding method in use (stored in the logs and shown on the Ask page)."""
    return "all-MiniLM-L6-v2" if _get_model() is not None else "hashed-bag-of-words (fallback)"


def using_minilm() -> bool:
    return _get_model() is not None


# ---------------- fallback: hashed bag of words ----------------
def _stem(w: str) -> str:
    """Very small stemmer so that policy/policies, expire/expiry, approve/approves match."""
    if w.endswith("ies") and len(w) > 5:
        w = w[:-3]
    else:
        for suffix in ("ing", "ed", "es", "s"):
            if w.endswith(suffix) and len(w) > len(suffix) + 3:
                w = w[: -len(suffix)]
                break
    if w.endswith(("e", "y")) and len(w) > 4:
        w = w[:-1]
    return w


def tokens(text: str) -> list[str]:
    """Lower-case stemmed words without filler words (also used by the offline answer writer)."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [_stem(w) for w in words if w not in STOP]


def _hash_embed(text: str) -> list[float]:
    toks = tokens(text)
    counts: dict[int, float] = {}
    for f in toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:])]:     # single words + word pairs
        slot = zlib.crc32(f.encode()) % HASH_DIM                      # crc32 = stable hash (same on every run)
        counts[slot] = counts.get(slot, 0) + 1
    vec = np.zeros(HASH_DIM, dtype=np.float32)
    for slot, c in counts.items():
        vec[slot] = 1 + math.log(c)                                   # repeated words count less and less
    norm = np.linalg.norm(vec)
    return (vec / norm).tolist() if norm else vec.tolist()


# ---------------- public functions ----------------
def embed_many(texts: list[str]) -> list[list[float]]:
    """Embed many texts at once (faster than one by one). MiniLM vectors come out already length 1."""
    model = _get_model()
    if model is None:
        return [_hash_embed(t) for t in texts]
    return [v.astype(np.float32).tolist() for v in model.embed(texts)]


def embed(text: str) -> list[float]:
    return embed_many([text])[0]


def cosine_scores(query_vec: list[float], chunk_vecs: list[list[float]]) -> np.ndarray:
    """Cosine similarity of one query against many chunks (vectors have length 1, so it is a dot product).
    A stored vector with a different size (made by the other model) scores 0 instead of crashing."""
    if not chunk_vecs:
        return np.array([])
    q = np.array(query_vec, dtype=np.float32)
    return np.array([float(np.dot(np.array(v, dtype=np.float32), q)) if len(v) == len(q) else 0.0
                     for v in chunk_vecs])
