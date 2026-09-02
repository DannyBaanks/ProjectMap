"""External language evidence seam (generic, offline, no execution).

Core no conoce ninguna toolchain particular (incluido Bolgang). Este modulo
solo valida y expone evidencia externa atribuible y verificable por hash.

Schema soportado (no obligatorio exacto):

{
  "schema": "projectmap.external-language-evidence/1",
  "records": [
    {
      "path": "relative/to/root/ambiguous.mal",
      "language": "malbolge",
      "verdict": "DEMONSTRATED",   # demonstrated | verified | inferred | rejected | inconclusive | conflicting | unknown
      "source": "malbolge-validator",
      "tool": "example-tool",
      "sha256": "abc...64hex...",
      "details": {"validator": "...", "execution": true}
    }
  ]
}

Reglas:
- evidence must be attributable to a source
- file identity should be hashable/verifiable where practical (sha256)
- stale evidence must not silently apply to changed file contents
- external evidence is evidence, not authority
- conflicting evidence must remain visible
- malformed evidence must fail safely
- Do not execute arbitrary commands from an evidence file.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from projectmap.core.evidence import Confidence, Evidence

SUPPORTED_SCHEMAS = {
    "projectmap.external-language-evidence/1",
}

_VERDICT_TO_CONFIDENCE = {
    "demonstrated": Confidence.DEMONSTRATED,
    "verified": Confidence.VERIFIED,
    "declared": Confidence.DECLARED,
    "inferred": Confidence.INFERRED,
    "inconclusive": Confidence.UNKNOWN,
    "rejected": Confidence.UNKNOWN,
    "unknown": Confidence.UNKNOWN,
    "conflicting": Confidence.CONFLICTING,
}

_REJECTED_VERDICTS = {"rejected", "inconclusive"}


@dataclass(frozen=True)
class ExternalLanguageRecord:
    path: str  # relative posix path
    language: str
    verdict: str  # normalized lower
    source: str
    tool: str | None
    sha256: str | None  # normalized lower hex or None
    details: dict[str, Any] | None

    def to_dict(self) -> dict:
        d: dict[str, Any] = {
            "path": self.path,
            "language": self.language,
            "verdict": self.verdict,
            "source": self.source,
        }
        if self.tool is not None:
            d["tool"] = self.tool
        if self.sha256 is not None:
            d["sha256"] = self.sha256
        if self.details is not None:
            d["details"] = self.details
        return d


def verdict_to_confidence(verdict: str) -> Confidence:
    return _VERDICT_TO_CONFIDENCE.get(verdict.lower(), Confidence.UNKNOWN)


def sha256_of_file(path: Path) -> str | None:
    try:
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def _normalize_sha256(s: str | None) -> str | None:
    if s is None:
        return None
    s = s.strip().lower()
    if len(s) == 64 and all(c in "0123456789abcdef" for c in s):
        return s
    # allow truncated? but we keep as is for matching; if invalid format we keep lower stripped
    return s


def load_external_evidence_file(path: str | Path) -> tuple[dict[str, list[ExternalLanguageRecord]], list[Evidence]]:
    """Loads external evidence JSON from path. Returns (by_file, parse_errors).

    Malformed evidence fails safely: returns empty mapping + error Evidence list.
    """
    p = Path(path)
    errors: list[Evidence] = []
    if not p.exists():
        errors.append(Evidence(claim=f"external evidence file not found: {p}", source="external-evidence:loader", confidence=Confidence.UNKNOWN))
        return {}, errors
    try:
        text = p.read_text(encoding="utf-8")
        data = json.loads(text)
    except Exception as e:  # noqa: BLE001
        errors.append(Evidence(claim=f"malformed external evidence JSON: {e}", source="external-evidence:loader", confidence=Confidence.UNKNOWN))
        return {}, errors

    return parse_external_evidence_data(data, source_hint=str(p))


def parse_external_evidence_data(data: Any, source_hint: str = "external-evidence") -> tuple[dict[str, list[ExternalLanguageRecord]], list[Evidence]]:
    """Parse already-loaded JSON data. Returns (by_file, errors)."""
    errors: list[Evidence] = []
    by_file: dict[str, list[ExternalLanguageRecord]] = {}

    if not isinstance(data, dict):
        errors.append(Evidence(claim=f"external evidence top-level must be object, got {type(data).__name__}", source=f"{source_hint}:loader", confidence=Confidence.UNKNOWN))
        return {}, errors

    schema = data.get("schema")
    if schema is not None and schema not in SUPPORTED_SCHEMAS:
        errors.append(Evidence(claim=f"unsupported external evidence schema: {schema}", source=f"{source_hint}:loader", confidence=Confidence.UNKNOWN))
        # still try to parse records

    records = data.get("records")
    if records is None:
        # also accept top-level list for convenience? No, require records key
        errors.append(Evidence(claim="external evidence missing 'records' list", source=f"{source_hint}:loader", confidence=Confidence.UNKNOWN))
        return {}, errors
    if not isinstance(records, list):
        errors.append(Evidence(claim=f"'records' must be list, got {type(records).__name__}", source=f"{source_hint}:loader", confidence=Confidence.UNKNOWN))
        return {}, errors

    for idx, rec in enumerate(records):
        if not isinstance(rec, dict):
            errors.append(Evidence(claim=f"record {idx} must be object", source=f"{source_hint}:loader", confidence=Confidence.UNKNOWN))
            continue
        path_val = rec.get("path")
        lang_val = rec.get("language")
        if not isinstance(path_val, str) or not path_val.strip():
            errors.append(Evidence(claim=f"record {idx} missing/invalid 'path'", source=f"{source_hint}:loader", confidence=Confidence.UNKNOWN))
            continue
        if not isinstance(lang_val, str) or not lang_val.strip():
            errors.append(Evidence(claim=f"record {idx} missing/invalid 'language'", source=f"{source_hint}:loader", confidence=Confidence.UNKNOWN))
            continue
        verdict_raw = rec.get("verdict", "inferred")
        if not isinstance(verdict_raw, str):
            verdict_raw = "inferred"
        verdict = verdict_raw.strip().lower() or "inferred"
        source = rec.get("source", "external-validator")
        if not isinstance(source, str) or not source.strip():
            source = "external-validator"
        tool = rec.get("tool")
        if tool is not None and not isinstance(tool, str):
            tool = str(tool)
        sha_raw = rec.get("sha256")
        sha = None
        if isinstance(sha_raw, str) and sha_raw.strip():
            sha = _normalize_sha256(sha_raw)
            # keep even if not 64 hex, will be treated as stale on mismatch
        details = rec.get("details")
        if details is not None and not isinstance(details, dict):
            details = {"value": details}

        # normalize path to posix relative without leading ./
        norm_path = path_val.strip().replace("\\", "/")
        if norm_path.startswith("./"):
            norm_path = norm_path[2:]
        # do NOT allow absolute paths silently; keep but mark?
        # absolute paths are suspicious but not executed; they just won't match any scanned file
        record = ExternalLanguageRecord(
            path=norm_path,
            language=lang_val.strip().lower(),
            verdict=verdict,
            source=source.strip(),
            tool=tool.strip() if isinstance(tool, str) and tool.strip() else None,
            sha256=sha,
            details=details,
        )
        by_file.setdefault(norm_path, []).append(record)

    return by_file, errors


def evidences_for_file(
    records: list[ExternalLanguageRecord],
    file_sha256: str | None,
) -> list[Evidence]:
    """Convert external records for a single file into Evidence objects.

    Handles stale hash, conflicting, and maps verdict -> confidence.
    No language upgrade decision here; caller decides final language.
    """
    out: list[Evidence] = []
    valid_records: list[ExternalLanguageRecord] = []

    for rec in records:
        # stale check
        if rec.sha256 is not None:
            if file_sha256 is None:
                # cannot verify file hash (unreadable)
                out.append(Evidence(
                    claim=f"external evidence {rec.verdict} {rec.language} from {rec.source} cannot verify: file unreadable, expected sha256 {rec.sha256[:12]}...",
                    source=rec.source, confidence=Confidence.UNKNOWN))
                continue
            if rec.sha256.lower() != file_sha256.lower():
                out.append(Evidence(
                    claim=f"stale external evidence for {rec.language} from {rec.source}: hash mismatch (evidence {rec.sha256[:12]}... vs file {file_sha256[:12]}...) [REJECTED]",
                    source=rec.source, confidence=Confidence.UNKNOWN))
                continue
        # not stale
        valid_records.append(rec)
        conf = verdict_to_confidence(rec.verdict)
        # If demonstrated/verified but no hash, downgrade to inferred (cannot verify identity)
        if rec.sha256 is None and rec.verdict.lower() in ("demonstrated", "verified"):
            # still keep original verdict in claim, but confidence is INFERRED to avoid silent trust
            out.append(Evidence(
                claim=f"external validator {rec.tool or rec.source}: {rec.verdict} {rec.language} for {rec.path} [NO HASH -> downgraded to inferred, not hash-verified]",
                source=rec.source, confidence=Confidence.INFERRED))
        else:
            # rejected/inconclusive etc keep UNKNOWN but visible
            label_extra = ""
            if rec.sha256:
                label_extra = f" sha256:{rec.sha256[:12]}..."
            if rec.details:
                # do not execute, just surface keys
                label_extra += f" details:{list(rec.details.keys())[:3]}"
            out.append(Evidence(
                claim=f"external validator {rec.tool or rec.source}: {rec.verdict} {rec.language} for {rec.path}{label_extra}",
                source=rec.source, confidence=conf))

    # conflicting detection: multiple valid records with differing language or contradictory verdicts
    if len(valid_records) > 1:
        langs = {r.language for r in valid_records}
        verdicts = {r.verdict for r in valid_records}
        # conflicting if >1 language or mix of demonstrated/rejected
        if len(langs) > 1 or len(verdicts) > 1:
            # Check if truly conflicting: any pair differs
            out.append(Evidence(
                claim=f"conflicting external evidence for {valid_records[0].path}: {len(valid_records)} records with languages {sorted(langs)} verdicts {sorted(verdicts)} [CONFLICTING]",
                source="external-evidence:resolver", confidence=Confidence.CONFLICTING))

    return out


def best_valid_record(
    records: list[ExternalLanguageRecord],
    file_sha256: str | None,
) -> ExternalLanguageRecord | None:
    """Best non-stale record with highest confidence (DEMONSTRATED > VERIFIED > ...)."""
    valid: list[ExternalLanguageRecord] = []
    for r in records:
        if r.sha256 is not None and file_sha256 is not None and r.sha256.lower() != file_sha256.lower():
            continue
        if r.sha256 is not None and file_sha256 is None:
            continue
        valid.append(r)
    if not valid:
        return None
    # rank by confidence
    rank = {
        Confidence.DEMONSTRATED: 4,
        Confidence.VERIFIED: 3,
        Confidence.DECLARED: 3,
        Confidence.INFERRED: 2,
        Confidence.UNKNOWN: 1,
        Confidence.CONFLICTING: 0,
    }

    def score(r: ExternalLanguageRecord) -> int:
        c = verdict_to_confidence(r.verdict)
        # downgrade no-hash demonstrated
        if r.sha256 is None and r.verdict.lower() in ("demonstrated", "verified"):
            c = Confidence.INFERRED
        return rank.get(c, 0)

    # higher score wins; tie break: demonstrated > verified; earlier wins
    return max(valid, key=score)
