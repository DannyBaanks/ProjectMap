"""Regression tests for ambiguous .mal handling + external evidence seam + census.

A. random.mal must NOT become VERIFIED Malbolge from extension alone.
B. declared.mal with manifest declaration must preserve DECLARED.
C. valid external evidence for matching file/hash can upgrade.
D. stale SHA must NOT silently validate.
E. conflicting external evidence must remain observable.
F. .malbolge is recognized consistently.
G. GitHub exporter still reports malbolge under unsupported_by_linguist.
H. common-language extension behavior does not regress.
I. fixtures continue to pass (also covered by other suites, here sanity).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from conftest import AMBIGUOUS, LINGUIST, MULTILANG  # type: ignore[import]

from projectmap.adapters.github import emit_github_artifacts, linguist_name
from projectmap.core.evidence import Confidence
from projectmap.core.external_evidence import parse_external_evidence_data, sha256_of_file
from projectmap.detectors.language import candidate_languages, extension_confidence, is_ambiguous_extension
from projectmap.exporters.census import generate_census, run_census
from projectmap.scanners.analyze import analyze


# --- A: ambiguous .mal not verified ---

def test_a_random_mal_not_verified(tmp_path: Path):
    (tmp_path / "random.mal").write_text("not malbolge at all", encoding="utf-8")
    model = analyze(tmp_path)
    fe = next(f for f in model.files if f.path == "random.mal")
    assert fe.language == "malbolge"
    assert fe.evidence[0].confidence == Confidence.INFERRED
    assert fe.evidence[0].source == "extension:ambiguous"
    assert "candidate" in fe.evidence[0].claim.lower()
    assert "not verified" in fe.evidence[0].claim.lower()


def test_a_ambiguous_extension_helpers():
    assert is_ambiguous_extension(".mal") is True
    assert is_ambiguous_extension(".py") is False
    assert candidate_languages(".mal") == ["malbolge"]
    assert candidate_languages(".malbolge") == ["malbolge"]
    assert extension_confidence(".mal") == Confidence.INFERRED
    assert extension_confidence(".malbolge") == Confidence.VERIFIED
    assert extension_confidence(".py") == Confidence.VERIFIED
    assert extension_confidence(".xyz") == Confidence.UNKNOWN


# --- B: declared.mal preserves DECLARED ---

def test_b_declared_mal_preserves_declared(tmp_path: Path):
    (tmp_path / "declared.mal").write_text("something", encoding="utf-8")
    pm = tmp_path / ".projectmap"
    pm.mkdir()
    (pm / "project.yaml").write_text('file_languages:\n  "declared.mal": malbolge\n', encoding="utf-8")
    model = analyze(tmp_path)
    fe = next(f for f in model.files if f.path == "declared.mal")
    assert fe.language == "malbolge"
    assert fe.evidence[0].confidence == Confidence.DECLARED
    assert fe.evidence[0].source == "manifest"


def test_b_declared_overrides_ambiguous(tmp_path: Path):
    # declared can also declare a different language for .mal (honest)
    (tmp_path / "declared.mal").write_text("hello", encoding="utf-8")
    pm = tmp_path / ".projectmap"
    pm.mkdir()
    (pm / "project.yaml").write_text('file_languages:\n  "declared.mal": python\n', encoding="utf-8")
    model = analyze(tmp_path)
    fe = next(f for f in model.files if f.path == "declared.mal")
    assert fe.language == "python"
    assert fe.evidence[0].confidence == Confidence.DECLARED


# --- C: valid external evidence upgrades ---

def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def test_c_valid_external_evidence_upgrades(tmp_path: Path):
    content = b"hello malbolge representative"
    p = tmp_path / "foo.mal"
    p.write_bytes(content)
    sha = _sha256_bytes(content)
    evidence = {
        "schema": "projectmap.external-language-evidence/1",
        "records": [
            {
                "path": "foo.mal",
                "language": "malbolge",
                "verdict": "DEMONSTRATED",
                "source": "malbolge-validator",
                "tool": "example-tool",
                "sha256": sha,
                "details": {"validator": "dummy", "execution": True}
            }
        ]
    }
    ev_path = tmp_path / "evidence.json"
    ev_path.write_text(json.dumps(evidence), encoding="utf-8")

    model = analyze(tmp_path, external_evidence=ev_path, compute_sha256=True)
    fe = next(f for f in model.files if f.path == "foo.mal")
    # final language should be malbolge
    assert fe.language == "malbolge"
    # should have at least 2 evidences: extension INFERRED + external DEMONSTRATED
    confidences = [e.confidence for e in fe.evidence]
    assert Confidence.INFERRED in confidences  # extension ambiguous
    assert Confidence.DEMONSTRATED in confidences  # external
    # sha should be stored
    assert fe.sha256 == sha
    # evidence sources should include external validator
    assert any(e.source == "malbolge-validator" for e in fe.evidence)


def test_c_valid_external_evidence_without_hash_downgraded(tmp_path: Path):
    """External DEMONSTRATED without sha must NOT silently become DEMONSTRATED."""
    (tmp_path / "foo.mal").write_text("content", encoding="utf-8")
    evidence = {
        "schema": "projectmap.external-language-evidence/1",
        "records": [
            {
                "path": "foo.mal",
                "language": "malbolge",
                "verdict": "DEMONSTRATED",
                "source": "validator-no-hash",
                "tool": "tool-x"
                # no sha256
            }
        ]
    }
    ev_path = tmp_path / "ev.json"
    ev_path.write_text(json.dumps(evidence), encoding="utf-8")
    model = analyze(tmp_path, external_evidence=ev_path)
    fe = next(f for f in model.files if f.path == "foo.mal")
    # should NOT have DEMONSTRATED (downgraded to INFERRED because no hash)
    assert Confidence.DEMONSTRATED not in [e.confidence for e in fe.evidence]
    assert Confidence.INFERRED in [e.confidence for e in fe.evidence]
    # claim should mention downgrade
    assert any("downgraded" in e.claim.lower() for e in fe.evidence)


# --- D: stale evidence must not validate ---

def test_d_stale_sha256_rejected(tmp_path: Path):
    (tmp_path / "foo.mal").write_text("current content", encoding="utf-8")
    stale_sha = "0" * 64
    evidence = {
        "schema": "projectmap.external-language-evidence/1",
        "records": [
            {
                "path": "foo.mal",
                "language": "malbolge",
                "verdict": "DEMONSTRATED",
                "source": "validator",
                "sha256": stale_sha
            }
        ]
    }
    ev_path = tmp_path / "ev.json"
    ev_path.write_text(json.dumps(evidence), encoding="utf-8")
    model = analyze(tmp_path, external_evidence=ev_path, compute_sha256=True)
    fe = next(f for f in model.files if f.path == "foo.mal")
    # must remain ambiguous INFERRED, not upgraded
    assert fe.language == "malbolge"
    assert fe.evidence[0].confidence == Confidence.INFERRED
    # stale evidence should be visible as UNKNOWN with REJECTED/stale claim
    assert any("stale" in e.claim.lower() for e in fe.evidence)
    assert any(e.confidence == Confidence.UNKNOWN and "stale" in e.claim.lower() for e in fe.evidence)
    # must NOT have DEMONSTRATED
    assert Confidence.DEMONSTRATED not in [e.confidence for e in fe.evidence]


def test_d_malformed_evidence_fails_safely(tmp_path: Path):
    (tmp_path / "foo.mal").write_text("hi", encoding="utf-8")
    ev_path = tmp_path / "bad.json"
    ev_path.write_text("{ not json", encoding="utf-8")
    model = analyze(tmp_path, external_evidence=ev_path)
    # should not crash, file should still be ambiguous INFERRED
    fe = next(f for f in model.files if f.path == "foo.mal")
    assert fe.language == "malbolge"
    assert "external_evidence_errors" in model.metadata


# --- E: conflicting external evidence visible ---

def test_e_conflicting_external_evidence_visible(tmp_path: Path):
    content = b"conflict test"
    (tmp_path / "foo.mal").write_bytes(content)
    sha = _sha256_bytes(content)
    evidence = {
        "schema": "projectmap.external-language-evidence/1",
        "records": [
            {
                "path": "foo.mal",
                "language": "malbolge",
                "verdict": "DEMONSTRATED",
                "source": "validator-a",
                "sha256": sha
            },
            {
                "path": "foo.mal",
                "language": "python",
                "verdict": "REJECTED",
                "source": "validator-b",
                "sha256": sha
            }
        ]
    }
    ev_path = tmp_path / "ev.json"
    ev_path.write_text(json.dumps(evidence), encoding="utf-8")
    model = analyze(tmp_path, external_evidence=ev_path, compute_sha256=True)
    fe = next(f for f in model.files if f.path == "foo.mal")
    # should have both external evidences plus conflicting marker
    assert len([e for e in fe.evidence if e.source in ("validator-a", "validator-b")]) == 2
    assert any(e.confidence == Confidence.CONFLICTING for e in fe.evidence)
    assert any("conflicting" in e.claim.lower() for e in fe.evidence)
    # must not be silently collapsed into certainty: conflicting should be present
    confidences = [e.confidence for e in fe.evidence]
    assert Confidence.CONFLICTING in confidences


def test_e_conflicting_languages_same_verdict(tmp_path: Path):
    content = b"conflict2"
    (tmp_path / "foo.mal").write_bytes(content)
    sha = _sha256_bytes(content)
    evidence = {
        "schema": "projectmap.external-language-evidence/1",
        "records": [
            {"path": "foo.mal", "language": "malbolge", "verdict": "verified", "source": "src-a", "sha256": sha},
            {"path": "foo.mal", "language": "python", "verdict": "verified", "source": "src-b", "sha256": sha},
        ]
    }
    ev_path = tmp_path / "ev.json"
    ev_path.write_text(json.dumps(evidence), encoding="utf-8")
    model = analyze(tmp_path, external_evidence=ev_path, compute_sha256=True)
    fe = next(f for f in model.files if f.path == "foo.mal")
    assert any(e.confidence == Confidence.CONFLICTING for e in fe.evidence)


# --- F: .malbolge recognized ---

def test_f_malbolge_extension_recognized(tmp_path: Path):
    (tmp_path / "hello.malbolge").write_text("candidate", encoding="utf-8")
    model = analyze(tmp_path)
    fe = next(f for f in model.files if f.path == "hello.malbolge")
    assert fe.language == "malbolge"
    assert fe.evidence[0].confidence == Confidence.VERIFIED
    assert fe.evidence[0].source == "extension"


def test_f_ambiguous_fixture_malbolge_verified():
    model = analyze(AMBIGUOUS)
    # representative.malbolge should be VERIFIED malbolge
    fe = next(f for f in model.files if f.path == "representative.malbolge")
    assert fe.language == "malbolge"
    assert fe.evidence[0].confidence == Confidence.VERIFIED
    # ambiguous.mal should be INFERRED
    fe2 = next(f for f in model.files if f.path == "ambiguous.mal")
    assert fe2.language == "malbolge"
    assert fe2.evidence[0].confidence == Confidence.INFERRED
    # unrelated-format.mal also INFERRED (not VERIFIED)
    fe3 = next(f for f in model.files if f.path == "unrelated-format.mal")
    assert fe3.language == "malbolge"
    assert fe3.evidence[0].confidence == Confidence.INFERRED


def test_f_linguist_fixture_has_malbolge_verified():
    model = analyze(LINGUIST)
    fe = next(f for f in model.files if f.path == "representative.malbolge")
    assert fe.language == "malbolge"
    assert fe.evidence[0].confidence == Confidence.VERIFIED


# --- G: GitHub exporter still reports malbolge unsupported ---

def test_g_github_reports_unsupported(tmp_path: Path):
    model = analyze(LINGUIST)
    out = tmp_path / "gh"
    emit_github_artifacts(out, model)
    rep = json.loads((out / "github-linguist-report.json").read_text(encoding="utf-8"))
    assert "malbolge" in rep["unsupported_by_linguist"]
    assert linguist_name("malbolge") is None


def test_g_github_malbolge_never_in_gitattributes(tmp_path: Path):
    model = analyze(LINGUIST)
    out = tmp_path / "gh"
    emit_github_artifacts(out, model)
    attrs = (out / ".gitattributes").read_text(encoding="utf-8")
    assert "malbolge" not in attrs
    # also for ambiguous fixture
    model2 = analyze(AMBIGUOUS)
    out2 = tmp_path / "gh2"
    emit_github_artifacts(out2, model2)
    attrs2 = (out2 / ".gitattributes").read_text(encoding="utf-8")
    assert "malbolge" not in attrs2


# --- H: common languages not regressed ---

def test_h_common_languages_verified(tmp_path: Path):
    # py, rs, cpp, go, js, java etc should remain VERIFIED
    files = {
        "a.py": "python",
        "b.rs": "rust",
        "c.cpp": "cpp",
        "d.go": "go",
        "e.js": "javascript",
        "f.java": "java",
        "g.cob": "cobol",
        "h.ts": "typescript",
    }
    for name in files:
        (tmp_path / name).write_text("x", encoding="utf-8")
    model = analyze(tmp_path)
    for name, expected_lang in files.items():
        fe = next(f for f in model.files if f.path == name)
        assert fe.language == expected_lang, name
        assert fe.evidence[0].confidence == Confidence.VERIFIED, f"{name} should be VERIFIED"
        assert fe.evidence[0].source == "extension"


def test_h_multilang_fixture_still_detects(tmp_path: Path):
    model = analyze(MULTILANG)
    langs = set(model.languages)
    assert {"python", "rust", "cpp", "go", "markdown"} <= langs


# --- I: existing fixtures sanity + census ---

def test_i_fixtures_lang_counts():
    # simple sanity: linguist fixture should have python, malbolge (ambiguous + verified), unknown
    model = analyze(LINGUIST)
    assert "python" in model.languages
    assert "malbolge" in model.languages
    assert "unknown" in model.languages


def test_census_generation_basic(tmp_path: Path):
    # create a small corpus with ambiguous and verified
    (tmp_path / "a.py").write_text("x=1", encoding="utf-8")
    (tmp_path / "b.mal").write_text("ambiguous", encoding="utf-8")
    (tmp_path / "c.malbolge").write_text("verified malbolge", encoding="utf-8")
    (tmp_path / "d.xyz").write_text("unknown", encoding="utf-8")
    model = analyze(tmp_path, compute_sha256=True)
    census = generate_census(model)
    assert census["total_files_scanned"] == 4
    assert census["candidate_files"] == 1  # only b.mal
    assert census["verified_files"] >= 2  # a.py + c.malbolge (and maybe others)
    assert ".mal" in census["by_extension"]
    assert ".malbolge" in census["by_extension"]
    assert "malbolge" in census["by_language_assessment"]
    assert census["notes"]["MAL_EXTENSION_UNAMBIGUOUS"] is False
    assert census["notes"]["MAL_EXTENSION_ALONE_PROVES_MALBOLGE"] is False
    assert census["notes"]["MALBOLGE_PROJECTMAP_SUPPORT"] is True
    assert census["notes"]["MALBOLGE_LINGUIST_SUPPORT"] is False
    # per file should have sha256 if computed
    for rec in census["per_file"]:
        assert "path" in rec
        assert "extension" in rec
        assert "candidates" in rec
        assert "confidence" in rec
        assert "sha256" in rec
        assert "evidence_sources" in rec


def test_census_with_external_evidence(tmp_path: Path):
    content = b"mal content"
    (tmp_path / "foo.mal").write_bytes(content)
    sha = _sha256_bytes(content)
    evidence = {
        "schema": "projectmap.external-language-evidence/1",
        "records": [
            {"path": "foo.mal", "language": "malbolge", "verdict": "DEMONSTRATED", "source": "validator", "sha256": sha}
        ]
    }
    ev_path = tmp_path / "ev.json"
    ev_path.write_text(json.dumps(evidence), encoding="utf-8")
    census = run_census(tmp_path, external_evidence=ev_path)
    assert census["verified_files"] >= 1
    assert census["candidate_files"] == 1
    # per file should show demonstrated
    rec = next(r for r in census["per_file"] if r["path"] == "foo.mal")
    assert rec["confidence"] in ("demonstrated", "verified")


def test_census_markdown_output(tmp_path: Path):
    (tmp_path / "a.py").write_text("x", encoding="utf-8")
    census = run_census(tmp_path)
    from projectmap.exporters.census import census_to_markdown
    md = census_to_markdown(census)
    assert "# Census" in md or "Census" in md
    assert "By extension" in md


def test_external_evidence_no_execution(tmp_path: Path):
    """Evidence file with suspicious details must not be executed."""
    (tmp_path / "foo.mal").write_text("hi", encoding="utf-8")
    evidence = {
        "schema": "projectmap.external-language-evidence/1",
        "records": [
            {
                "path": "foo.mal",
                "language": "malbolge",
                "verdict": "DEMONSTRATED",
                "source": "evil",
                "sha256": "0"*64,
                "details": {"exec": "rm -rf /", "command": "shutdown now"}
            }
        ]
    }
    ev_path = tmp_path / "ev.json"
    ev_path.write_text(json.dumps(evidence), encoding="utf-8")
    # should not execute anything, just be processed as evidence (stale)
    model = analyze(tmp_path, external_evidence=ev_path)
    fe = next(f for f in model.files if f.path == "foo.mal")
    # stale should be UNKNOWN, not executed
    assert any("stale" in e.claim.lower() for e in fe.evidence)
    # ensure no file was created by execution
    assert not (tmp_path / "evil").exists()
