"""Offline language census (generic ambiguous-language study).

Consume un corpus ya descargado (scan read-only) + opcional evidencia externa,
y produce un census JSON (+ opcional Markdown) con:

  total_files_scanned
  candidate_files
  verified_files
  inconclusive_files
  rejected_false_positives
  by_extension
  by_language_assessment
  unique_repositories / unique_owners (si se provee metadata)
  per-file records: path, extension, candidate, final assessment, confidence, sources, sha256, reason

No hace crawl de GitHub; es offline/export.
No infiere repo owner desde filesystem path salvo si se da como metadata.
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

from projectmap.core.evidence import Confidence
from projectmap.core.model import ProjectModel
from projectmap.scanners.analyze import analyze


def generate_census(
    model: ProjectModel,
    repo_metadata: dict[str, dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Generate census dict from an already-analyzed ProjectModel.

    repo_metadata: optional mapping path -> {"repo": "...", "owner": "..."} o
                   {"repository": "...", "owner": "..."} para contar unique_repositories/owners.
                   Si no se provee, esos campos son 0 / no inferidos.
    """
    total = len(model.files)
    by_ext: Counter = Counter()
    by_lang: Counter = Counter()
    by_confidence: Counter = Counter()
    candidate_files = 0
    verified_files = 0
    inconclusive_files = 0
    rejected_false_positives = 0

    per_file: list[dict[str, Any]] = []

    for f in model.files:
        ext = Path(f.path).suffix.lower()
        by_ext[ext or "(no-ext)"] += 1
        lang_key = f.language or "unknown"
        by_lang[lang_key] += 1

        # confidence is best evidence? Use language evidence (first) plus external max
        # Determine dominant confidence for classification
        # Priority: DEMONSTRATED > VERIFIED > DECLARED > INFERRED > UNKNOWN > CONFLICTING
        conf = f.evidence[0].confidence if f.evidence else Confidence.UNKNOWN
        # if external evidence has higher confidence and not stale, use max
        # We look at all evidences and take max by rank, but stale are UNKNOWN so not max
        rank = {
            Confidence.DEMONSTRATED: 5,
            Confidence.VERIFIED: 4,
            Confidence.DECLARED: 3,
            Confidence.INFERRED: 2,
            Confidence.UNKNOWN: 1,
            Confidence.CONFLICTING: 0,
        }
        # find max confidence among evidences (for summary)
        max_conf = conf
        for e in f.evidence:
            if rank.get(e.confidence, 0) > rank.get(max_conf, 0):
                max_conf = e.confidence
        # but for verified_files counting, we want extension VERIFIED or external DEMONSTRATED/VERIFIED hash-verified
        # count verified if max_conf in (VERIFIED, DEMONSTRATED, DECLARED) and language != unknown
        if lang_key != "unknown" and max_conf in (Confidence.VERIFIED, Confidence.DEMONSTRATED, Confidence.DECLARED):
            # distinguish ambiguous INFERRED should not be verified
            # if primary evidence was ambiguous INFERRED and no external upgrade, max_conf stays INFERRED
            verified_files += 1
        # candidate: ambiguous extension files (source extension:ambiguous)
        is_candidate = any(e.source == "extension:ambiguous" for e in f.evidence)
        if is_candidate:
            candidate_files += 1
        # inconclusive: unknown or inferred without verification
        if max_conf in (Confidence.UNKNOWN, Confidence.INFERRED) or lang_key == "unknown":
            # if candidate but not verified, it's inconclusive; if unknown ext also
            inconclusive_files += 1
        # rejected: external evidence says rejected/inconclusive or stale hash shows false positive
        has_rejected = any("rejected" in e.claim.lower() or "stale" in e.claim.lower() or "rejected" == e.claim.lower() for e in f.evidence)
        # also verdict rejected gives UNKNOWN but claim contains rejected
        if is_candidate and has_rejected:
            rejected_false_positives += 1

        by_confidence[max_conf.value] += 1

        per_file.append({
            "path": f.path,
            "extension": ext,
            "candidates": list(f.candidates) if f.candidates else [],
            "language": f.language,
            "confidence": max_conf.value,
            "confidence_detail": conf.value,
            "sha256": f.sha256,
            "evidence": [e.to_dict() for e in f.evidence],
            "evidence_sources": [e.source for e in f.evidence],
            "reason": "; ".join(e.claim for e in f.evidence),
        })

    # by_language_assessment: group by language + confidence
    by_lang_assessment: dict[str, Any] = {}
    for lang, cnt in by_lang.items():
        # count per confidence for this language
        conf_counts: Counter = Counter()
        for rec in per_file:
            if rec["language"] == lang:
                conf_counts[rec["confidence"]] += 1
        by_lang_assessment[lang] = {
            "files": cnt,
            "by_confidence": dict(conf_counts),
        }

    # unique repositories/owners if supplied
    unique_repos = 0
    unique_owners = 0
    if repo_metadata:
        repos = set()
        owners = set()
        for f in model.files:
            meta = repo_metadata.get(f.path)
            if meta:
                repo = meta.get("repo") or meta.get("repository")
                owner = meta.get("owner")
                if repo:
                    repos.add(repo)
                if owner:
                    owners.add(owner)
        unique_repos = len(repos)
        unique_owners = len(owners)

    return {
        "total_files_scanned": total,
        "candidate_files": candidate_files,
        "verified_files": verified_files,
        "inconclusive_files": inconclusive_files,
        "rejected_false_positives": rejected_false_positives,
        "by_extension": dict(sorted(by_ext.items())),
        "by_language_assessment": by_lang_assessment,
        "by_confidence": dict(sorted(by_confidence.items())),
        "unique_repositories": unique_repos,
        "unique_owners": unique_owners,
        "per_file": per_file,
        # honesty markers
        "notes": {
            "projectmap_recognizes_malbolge": True,
            "linguist_supports_malbolge": False,
            "MAL_EXTENSION_UNAMBIGUOUS": False,
            "MAL_EXTENSION_ALONE_PROVES_MALBOLGE": False,
            "MALBOLGE_PROJECTMAP_SUPPORT": True,
            "MALBOLGE_LINGUIST_SUPPORT": False,
            "census_is_evidence_collection_not_linguist_proof": True,
        },
    }


def census_to_markdown(census: dict[str, Any], title: str = "Language Census") -> str:
    out: list[str] = []
    out.append(f"# {title}")
    out.append("")
    out.append(f"Total files scanned: **{census['total_files_scanned']}**")
    out.append(f"- Candidate files (ambiguous): {census['candidate_files']}")
    out.append(f"- Verified files: {census['verified_files']}")
    out.append(f"- Inconclusive: {census['inconclusive_files']}")
    out.append(f"- Rejected false positives: {census['rejected_false_positives']}")
    if census.get("unique_repositories"):
        out.append(f"- Unique repositories: {census['unique_repositories']}")
        out.append(f"- Unique owners: {census['unique_owners']}")
    out.append("")
    out.append("## By extension")
    out.append("")
    out.append("| Extension | Files |")
    out.append("|---|---|")
    for ext, cnt in sorted(census["by_extension"].items()):
        out.append(f"| {ext or '(no-ext)'} | {cnt} |")
    out.append("")
    out.append("## By language assessment")
    out.append("")
    out.append("| Language | Files | By confidence |")
    out.append("|---|---|---|")
    for lang, data in sorted(census["by_language_assessment"].items()):
        byc = ", ".join(f"{k}:{v}" for k, v in sorted(data["by_confidence"].items()))
        out.append(f"| {lang} | {data['files']} | {byc} |")
    out.append("")
    out.append("## Notes")
    out.append("")
    out.append("- ProjectMap can recognize/report Malbolge; GitHub Linguist support = unsupported_by_linguist")
    out.append("- Census is evidence collection, NOT proof of Linguist eligibility")
    out.append("- MANY_FILES_OWNED_BY_ONE_USER != WIDESPREAD_ADOPTION")
    out.append("")
    out.append("## Per-file (sample)")
    out.append("")
    out.append("| Path | Ext | Candidates | Language | Confidence | SHA256 | Reason |")
    out.append("|---|---|---|---|---|---|---|")
    for rec in census["per_file"][:100]:
        sha = (rec["sha256"] or "")[:12]
        cands = ",".join(rec["candidates"]) if rec["candidates"] else "-"
        reason = rec["reason"].replace("|", "/")[:80]
        out.append(f"| {rec['path']} | {rec['extension']} | {cands} | {rec['language'] or '-'} | {rec['confidence']} | {sha} | {reason} |")
    if len(census["per_file"]) > 100:
        out.append(f"| ... | | | | | | ({len(census['per_file'])-100} more) |")
    return "\n".join(out)


def run_census(
    root: str | Path,
    external_evidence: str | Path | None = None,
    repo_metadata_path: str | Path | None = None,
    compute_sha256: bool = True,
) -> dict[str, Any]:
    """Convenience: analyze + generate census in one call (offline)."""
    repo_metadata = None
    if repo_metadata_path is not None:
        p = Path(repo_metadata_path)
        if p.exists():
            try:
                repo_metadata = json.loads(p.read_text(encoding="utf-8"))
                # support either {"path": {"owner":.., "repo":..}} or list
                if isinstance(repo_metadata, list):
                    # list of {path, owner, repo}
                    meta_dict: dict[str, dict] = {}
                    for item in repo_metadata:
                        if isinstance(item, dict) and "path" in item:
                            meta_dict[item["path"]] = item
                    repo_metadata = meta_dict
            except Exception:
                repo_metadata = None
    model = analyze(root, external_evidence=external_evidence, compute_sha256=compute_sha256)
    return generate_census(model, repo_metadata=repo_metadata)
