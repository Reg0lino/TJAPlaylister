#!/usr/bin/env python3
"""Portable JSON persistence for TJAPlaylister chart analyses.

Each physical TJA file receives its own deterministic JSON record. Records are
keyed by the chart's relative path under Songs, while source-content hashes and
analyzer versions determine whether a cached analysis can be reused.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Iterable

from tja_playlister_analysis import ANALYZER_VERSION, SCHEMA_VERSION


_RECORD_PREFIX = "chart_"
_RECORD_SUFFIX = ".json"
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class AnalysisStoreError(RuntimeError):
    """Raised when an analysis record cannot safely be stored or addressed."""


class TjaAnalysisStore:
    """Store one portable JSON analysis per physical TJA file."""

    def __init__(self, analysis_dir: str | Path, songs_root: str | Path):
        self.analysis_dir = Path(analysis_dir).expanduser()
        self.songs_root = Path(songs_root).expanduser()

    def relative_path_for(self, tja_path: str | Path) -> str:
        """Return a safe, normalized path relative to Songs."""
        source = Path(tja_path).expanduser()
        if source.suffix.casefold() != ".tja":
            raise AnalysisStoreError(f"Analysis source must be a .tja file: {source}")
        try:
            resolved_root = self.songs_root.resolve(strict=True)
            resolved_source = source.resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise AnalysisStoreError(f"Could not resolve chart or Songs folder: {exc}") from exc
        if not resolved_root.is_dir():
            raise AnalysisStoreError(f"Songs folder does not exist: {resolved_root}")
        if not resolved_source.is_file():
            raise AnalysisStoreError(f"TJA file does not exist: {resolved_source}")
        try:
            relative = resolved_source.relative_to(resolved_root)
        except ValueError as exc:
            raise AnalysisStoreError(
                f"Chart is outside the configured Songs folder: {resolved_source}"
            ) from exc
        return relative.as_posix()

    @staticmethod
    def _record_id(relative_path: str) -> str:
        # Case-folding makes IDs stable across Windows path casing differences.
        normalized = relative_path.replace("\\", "/").casefold()
        digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        return digest

    def record_path_for(self, tja_path: str | Path) -> Path:
        """Return the deterministic JSON destination for a physical chart."""
        relative = self.relative_path_for(tja_path)
        record_id = self._record_id(relative)
        return self.analysis_dir / f"{_RECORD_PREFIX}{record_id}{_RECORD_SUFFIX}"

    @staticmethod
    def _fingerprint(path: Path) -> tuple[str, int]:
        digest = hashlib.sha256()
        size = 0
        try:
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
                    size += len(chunk)
        except OSError as exc:
            raise AnalysisStoreError(f"Could not fingerprint chart {path}: {exc}") from exc
        return digest.hexdigest(), size

    @staticmethod
    def _validate_payload(record: Any) -> dict[str, Any]:
        if not isinstance(record, dict):
            raise AnalysisStoreError("Analysis payload must be a JSON object.")
        required = {"schema_version", "analyzer_version", "source", "metadata", "courses", "warnings"}
        missing = sorted(required - record.keys())
        if missing:
            raise AnalysisStoreError(f"Analysis payload is missing required fields: {', '.join(missing)}")
        if not isinstance(record.get("source"), dict):
            raise AnalysisStoreError("Analysis payload source must be an object.")
        if not isinstance(record.get("metadata"), dict):
            raise AnalysisStoreError("Analysis payload metadata must be an object.")
        if not isinstance(record.get("courses"), list):
            raise AnalysisStoreError("Analysis payload courses must be a list.")
        if not isinstance(record.get("warnings"), list):
            raise AnalysisStoreError("Analysis payload warnings must be a list.")
        try:
            int(record["schema_version"])
            int(record["analyzer_version"])
        except (TypeError, ValueError) as exc:
            raise AnalysisStoreError("Analysis payload versions must be integers.") from exc
        return record

    def save_analysis(self, tja_path: str | Path, analysis: dict[str, Any]) -> Path:
        """Validate and atomically persist an analysis for its physical source.

        The analyzer's absolute ``source.path`` is not written to disk. A
        portable ``source.relative_path`` is stored instead. The source is
        re-fingerprinted immediately before the write to avoid saving a result
        for a file that changed while it was being analyzed.
        """
        source_path = Path(tja_path).expanduser().resolve(strict=True)
        relative = self.relative_path_for(source_path)
        try:
            copied = json.loads(json.dumps(analysis, ensure_ascii=False, allow_nan=False))
        except (TypeError, ValueError) as exc:
            raise AnalysisStoreError(f"Analysis payload is not valid JSON data: {exc}") from exc
        record = self._validate_payload(copied)
        source_info = record["source"]
        recorded_hash = str(source_info.get("sha256") or "").casefold()
        if not _SHA256_RE.fullmatch(recorded_hash):
            raise AnalysisStoreError("Analysis payload has no valid source SHA-256 fingerprint.")
        current_hash, current_size = self._fingerprint(source_path)
        if recorded_hash != current_hash:
            raise AnalysisStoreError(
                "The TJA file changed after analysis. Analyze it again before saving."
            )
        recorded_size = source_info.get("size_bytes")
        try:
            if recorded_size is not None and int(recorded_size) != current_size:
                raise AnalysisStoreError("Analysis size does not match the current TJA file.")
            schema_version = int(record.get("schema_version", -1))
            analyzer_version = int(record.get("analyzer_version", -1))
        except (TypeError, ValueError) as exc:
            raise AnalysisStoreError("Analysis versions and source size must be valid integers.") from exc
        if schema_version != SCHEMA_VERSION:
            raise AnalysisStoreError("Analysis schema version is not supported by this store.")
        if analyzer_version != ANALYZER_VERSION:
            raise AnalysisStoreError("Analysis was produced by a different analyzer version.")

        source_info.pop("path", None)
        source_info["relative_path"] = relative
        source_info["sha256"] = current_hash
        source_info["size_bytes"] = current_size

        destination = self.analysis_dir / f"{_RECORD_PREFIX}{self._record_id(relative)}{_RECORD_SUFFIX}"
        self.analysis_dir.mkdir(parents=True, exist_ok=True)
        temp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="\n",
                prefix=f".{destination.stem}.",
                suffix=".tmp",
                dir=self.analysis_dir,
                delete=False,
            ) as stream:
                temp_path = Path(stream.name)
                json.dump(record, stream, ensure_ascii=False, indent=2, allow_nan=False)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_path, destination)
            temp_path = None
        except (OSError, TypeError, ValueError) as exc:
            raise AnalysisStoreError(f"Could not write analysis record {destination}: {exc}") from exc
        finally:
            if temp_path is not None:
                try:
                    temp_path.unlink(missing_ok=True)
                except OSError:
                    pass
        return destination

    def load_current(self, tja_path: str | Path) -> dict[str, Any] | None:
        """Load a cached record only when source and analyzer versions match.

        Missing, corrupt, old-version, moved, or content-stale records are
        treated as cache misses. A subsequent ``save_analysis`` replaces the
        stale record at the same deterministic location.
        """
        relative = self.relative_path_for(tja_path)
        source_path = Path(tja_path).expanduser().resolve(strict=True)
        record_path = self.analysis_dir / f"{_RECORD_PREFIX}{self._record_id(relative)}{_RECORD_SUFFIX}"
        if not record_path.is_file():
            return None
        try:
            record = json.loads(record_path.read_text(encoding="utf-8"))
            self._validate_payload(record)
        except (OSError, UnicodeError, json.JSONDecodeError, AnalysisStoreError, TypeError, ValueError):
            return None

        if record.get("schema_version") != SCHEMA_VERSION:
            return None
        if record.get("analyzer_version") != ANALYZER_VERSION:
            return None
        source = record.get("source") or {}
        if str(source.get("relative_path") or "").replace("\\", "/").casefold() != relative.casefold():
            return None
        try:
            current_hash, current_size = self._fingerprint(source_path)
        except AnalysisStoreError:
            return None
        if str(source.get("sha256") or "").casefold() != current_hash:
            return None
        try:
            if int(source.get("size_bytes", -1)) != current_size:
                return None
        except (TypeError, ValueError):
            return None
        return record

    def prune_missing(self, known_tja_paths: Iterable[str | Path] | None = None) -> int:
        """Remove records whose source charts no longer exist.

        When ``known_tja_paths`` is supplied, only records whose normalized
        relative paths are absent from that set are removed. Otherwise the
        method checks each record's relative path against ``songs_root``.
        Corrupt or unrecognized files are deliberately left untouched.
        """
        if not self.analysis_dir.is_dir():
            return 0

        known: set[str] | None = None
        if known_tja_paths is not None:
            known = set()
            for item in known_tja_paths:
                try:
                    rel = self.relative_path_for(item)
                except AnalysisStoreError:
                    continue
                known.add(rel.casefold())

        removed = 0
        try:
            root = self.songs_root.resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise AnalysisStoreError(f"Songs folder is unavailable; refusing to prune analysis records: {exc}") from exc
        if not root.is_dir():
            raise AnalysisStoreError(f"Songs folder is unavailable; refusing to prune analysis records: {root}")
        for record_path in self.analysis_dir.glob(f"{_RECORD_PREFIX}*{_RECORD_SUFFIX}"):
            try:
                record = json.loads(record_path.read_text(encoding="utf-8"))
                source = record.get("source") if isinstance(record, dict) else None
                relative = source.get("relative_path") if isinstance(source, dict) else None
                if not isinstance(relative, str) or not relative:
                    continue
                candidate = (root / Path(relative.replace("\\", "/"))).resolve(strict=False)
                candidate.relative_to(root)
                expected_name = f"{_RECORD_PREFIX}{self._record_id(relative)}{_RECORD_SUFFIX}"
                if record_path.name != expected_name:
                    continue
                if known is not None:
                    should_remove = relative.casefold() not in known
                else:
                    should_remove = not candidate.is_file()
                if should_remove:
                    record_path.unlink()
                    removed += 1
            except (OSError, UnicodeError, json.JSONDecodeError, ValueError):
                continue
        return removed
