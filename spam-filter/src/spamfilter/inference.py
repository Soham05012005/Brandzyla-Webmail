"""Model loading and classification (serving side).

Security notes:
  * model.joblib is a pickle. We hash the exact bytes we are about to unpickle and compare
    with metadata.json's artifact_sha256 BEFORE unpickling, and unpickle from those same
    bytes (no check-then-reopen race). Only load artifacts from a trusted store.
  * The artifact must have been trained with the same preprocess.PREPROCESS_VERSION.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple, Sequence

import joblib

from . import preprocess

log = logging.getLogger("spamfilter.inference")

LABELS = ("spam", "suspicious", "ham")


class ModelLoadError(RuntimeError):
    """Artifact is missing, corrupt, tampered with, or incompatible."""


class Prediction(NamedTuple):
    label: str
    spam_score: float
    model_version: str
    applied_policy: str = "default"  # "default" | "short_message"


class MailInput(NamedTuple):
    subject: str | None
    body: str | None
    is_html: bool | None = None


def resolve_model_dir(models_root: str | Path) -> Path:
    """Follow models/LATEST. If `models_root` is itself a version dir, return it."""
    root = Path(models_root)
    latest = root / "LATEST"
    if latest.is_file():
        version = latest.read_text(encoding="utf-8").strip()
        if not version or "/" in version or "\\" in version or version.startswith("."):
            raise ModelLoadError(f"invalid version string in {latest}")
        return root / version
    if (root / "model.joblib").is_file():
        return root
    raise ModelLoadError(f"no LATEST file or model.joblib under {root}")


def decide_label(score: float, spam_threshold: float, suspicious_threshold: float) -> str:
    if score >= spam_threshold:
        return "spam"
    if score >= suspicious_threshold:
        return "suspicious"
    return "ham"


def _validate_thresholds(spam: float, suspicious: float) -> None:
    if not (0.0 <= suspicious <= spam <= 1.0):
        raise ModelLoadError(
            f"invalid thresholds: need 0 <= suspicious ({suspicious}) <= spam ({spam}) <= 1"
        )


def parse_short_policy(raw) -> dict | None:
    """Validate metadata['short_message_policy']; None if absent."""
    if raw is None:
        return None
    try:
        mt = raw["max_tokens"]
        th = raw["thresholds"]
        spam, susp = th["spam"], th["suspicious"]
        req = raw.get("require_no_url", True)
        ok = (
            isinstance(mt, int) and not isinstance(mt, bool) and mt >= 1
            and isinstance(req, bool)
            and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (spam, susp))
            and 0.0 <= susp <= spam <= 1.0
        )
    except (KeyError, TypeError):
        ok = False
    if not ok:
        raise ModelLoadError("invalid short_message_policy in metadata.json")
    return {"max_tokens": mt, "require_no_url": req,
            "thresholds": {"spam": float(spam), "suspicious": float(susp)}}


class SpamModel:
    def __init__(self, pipeline, metadata: dict, spam_threshold: float, suspicious_threshold: float):
        _validate_thresholds(spam_threshold, suspicious_threshold)
        # Fixed by the artifact; env/argument overrides of the normal thresholds never touch it.
        self.short_policy = parse_short_policy(metadata.get("short_message_policy"))
        self._pipeline = pipeline
        self.metadata = metadata
        self.model_version: str = metadata["model_version"]
        self.spam_threshold = float(spam_threshold)
        self.suspicious_threshold = float(suspicious_threshold)
        classes = list(getattr(pipeline, "classes_", [0, 1]))
        self._pos = classes.index(1) if 1 in classes else 1

    # ------------------------------------------------------------------ loading
    @classmethod
    def load(
        cls,
        model_dir: str | Path,
        spam_threshold: float | None = None,
        suspicious_threshold: float | None = None,
    ) -> "SpamModel":
        d = Path(model_dir)
        meta_path, model_path = d / "metadata.json", d / "model.joblib"
        try:
            metadata = json.loads(meta_path.read_text(encoding="utf-8"))
            data = model_path.read_bytes()
        except (OSError, ValueError) as e:
            raise ModelLoadError(f"cannot read artifact in {d}: {e}") from e

        for key in ("model_version", "artifact_sha256", "preprocess_version", "thresholds"):
            if key not in metadata:
                raise ModelLoadError(f"metadata.json missing '{key}'")

        actual = hashlib.sha256(data).hexdigest()
        if actual != metadata["artifact_sha256"]:
            raise ModelLoadError(
                f"model.joblib sha256 mismatch (expected {metadata['artifact_sha256']}, got {actual}); "
                "refusing to unpickle"
            )
        if metadata["preprocess_version"] != preprocess.PREPROCESS_VERSION:
            raise ModelLoadError(
                f"preprocess_version mismatch: artifact={metadata['preprocess_version']!r} "
                f"service={preprocess.PREPROCESS_VERSION!r}; retrain or deploy matching code"
            )

        try:
            import sklearn

            trained = metadata.get("sklearn_version")
            if trained and trained != sklearn.__version__:
                log.warning(
                    "sklearn version differs from training (trained=%s, runtime=%s)",
                    trained, sklearn.__version__,
                )
        except ImportError:  # pragma: no cover
            pass

        try:
            pipeline = joblib.load(io.BytesIO(data))
        except Exception as e:
            raise ModelLoadError(f"failed to unpickle model: {type(e).__name__}") from e
        if not hasattr(pipeline, "predict_proba"):
            raise ModelLoadError("loaded object has no predict_proba")

        th = metadata["thresholds"]
        spam_t = spam_threshold if spam_threshold is not None else th["spam"]
        susp_t = suspicious_threshold if suspicious_threshold is not None else th["suspicious"]
        return cls(pipeline, metadata, spam_t, susp_t)

    # ------------------------------------------------------------ classification
    @property
    def thresholds(self) -> dict[str, float]:
        return {"spam": self.spam_threshold, "suspicious": self.suspicious_threshold}

    def _resolve(self, spam_threshold, suspicious_threshold) -> tuple[float, float]:
        s = self.spam_threshold if spam_threshold is None else spam_threshold
        u = self.suspicious_threshold if suspicious_threshold is None else suspicious_threshold
        _validate_thresholds(s, u)
        return s, u

    def classify_batch(
        self,
        messages: Sequence[MailInput | tuple],
        spam_threshold: float | None = None,
        suspicious_threshold: float | None = None,
    ) -> list[Prediction]:
        """Classify many messages with ONE predict_proba call.

        Messages whose normalized text is empty carry no signal: they are always "ham" with
        score 0.0 and never reach the model (fail-open, deterministic).
        """
        s, u = self._resolve(spam_threshold, suspicious_threshold)
        texts: list[str] = []
        idx: list[int] = []
        for i, m in enumerate(messages):
            m = MailInput(*m)
            text = preprocess.build_model_input(m.subject, m.body, m.is_html)
            if text:
                texts.append(text)
                idx.append(i)
        sp = self.short_policy
        short = [False] * len(messages)
        if sp:
            for i, t in zip(idx, texts):
                toks = t.split(" ")
                short[i] = len(toks) <= sp["max_tokens"] and not (
                    sp["require_no_url"] and preprocess.URL_TOKEN in toks)
        scores = [0.0] * len(messages)
        if texts:
            probs = self._pipeline.predict_proba(texts)[:, self._pos]
            for i, p in zip(idx, probs):
                scores[i] = float(p)
        out = []
        for i, sc in enumerate(scores):
            if short[i]:
                th = sp["thresholds"]
                out.append(Prediction(decide_label(sc, th["spam"], th["suspicious"]), sc,
                                      self.model_version, "short_message"))
            else:
                out.append(Prediction(decide_label(sc, s, u), sc, self.model_version))
        return out

    def classify(
        self,
        subject: str | None,
        body: str | None,
        is_html: bool | None = None,
        spam_threshold: float | None = None,
        suspicious_threshold: float | None = None,
    ) -> Prediction:
        return self.classify_batch(
            [MailInput(subject, body, is_html)], spam_threshold, suspicious_threshold
        )[0]

    def classify_raw(
        self,
        raw: bytes | str,
        spam_threshold: float | None = None,
        suspicious_threshold: float | None = None,
    ) -> Prediction:
        p = preprocess.parse_raw_email(raw)
        return self.classify(p.subject, p.body, p.is_html, spam_threshold, suspicious_threshold)
