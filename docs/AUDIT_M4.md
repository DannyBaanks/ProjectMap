# AUDIT M4 — Malbolge ambiguity, external evidence, offline census

Fecha: 2026-09-02
Repo: ProjectMap (solo este repo tocado; verificado `git rev-parse --show-toplevel`)
Branch: local (no push)

## Verdicts

MAL_AMBIGUITY_FIXED = TRUE
MALBOLGE_EXTENSION_SUPPORTED = TRUE
EXTERNAL_EVIDENCE_SEAM = TRUE
STALE_EVIDENCE_REJECTED = TRUE
CONFLICTING_EVIDENCE_VISIBLE = TRUE
OFFLINE_CENSUS_READY = TRUE
GITHUB_LINGUIST_BOUNDARY_PRESERVED = TRUE
COMMON_LANGUAGE_REGRESSION = TRUE
TESTS_PASS = TRUE

MALBOLGE_USAGE_GATE_DEMONSTRATED = NOT_DEMONSTRATED
WIDESPREAD_MALBOLGE_ADOPTION = NOT_DEMONSTRATED

## Evidence

### MAL_AMBIGUITY_FIXED = TRUE
- `projectmap/detectors/language.py: _EXT_TO_LANG` no longer contains `.mal`; moved to `_AMBIGUOUS_EXT_TO_LANG`.
- `detect_language` returns `INFERRED` `extension:ambiguous` for `.mal` with claim "candidate, not verified".
- Test A: `random.mal` → INFERRED, not VERIFIED (22 M4 tests, `test_a_random_mal_not_verified`).

### MALBOLGE_EXTENSION_SUPPORTED = TRUE
- `_EXT_TO_LANG` contains `.malbolge -> malbolge` (VERIFIED).
- Test F: `representative.malbolge` → VERIFIED; `fixtures/ambiguous/representative.malbolge` and `fixtures/linguist/representative.malbolge` pass.

### EXTERNAL_EVIDENCE_SEAM = TRUE
- `projectmap/core/external_evidence.py` — generic, schema `projectmap.external-language-evidence/1`, no hardcode Bolgang.
- Core no importa network/cloud (verificado `test_core_neutral`).
- CLI: `scan --external-evidence`, `census --external-evidence`, `export --external-evidence`.
- Test C: valid hash-verified DEMONSTRATED upgrades; no-hash downgraded to INFERRED.

### STALE_EVIDENCE_REJECTED = TRUE
- `evidences_for_file` checks sha256 mismatch → UNKNOWN + "stale" claim, does NOT upgrade.
- Test D: stale SHA 0*64 → no DEMONSTRATED, stale visible; malformed JSON → `external_evidence_errors` metadata, not crash.

### CONFLICTING_EVIDENCE_VISIBLE = TRUE
- Multiple valid records with differing language/verdict → extra CONFLICTING evidence, both sources kept.
- Test E: two records (malbolge DEMONSTRATED + python REJECTED) → CONFLICTING visible, not collapsed.

### OFFLINE_CENSUS_READY = TRUE
- `projectmap/exporters/census.py` + `run_census` + `census_to_markdown` + CLI `projectmap census`.
- Output: total/candidate/verified/inconclusive/rejected, by_extension, by_language_assessment, by_confidence, unique_repositories/owners (only with explicit metadata), per_file with path/extension/candidates/language/confidence/sha256/evidence_sources/reason.
- No network crawl; offline only. Tested `test_census_*`.

### GITHUB_LINGUIST_BOUNDARY_PRESERVED = TRUE
- `projectmap/adapters/github.py` still has `malbolge` in `_UNSUPPORTED`, `linguist_name("malbolge") is None`.
- Emit → `unsupported_by_linguist` contains malbolge, `.gitattributes` never contains malbolge.
- Tests G: `test_g_github_reports_unsupported`, `test_g_github_malbolge_never_in_gitattributes`.

### COMMON_LANGUAGE_REGRESSION = TRUE
- `.py`/`.rs`/`.cpp`/`.go`/`.js`/`.java`/`.cob`/`.ts` remain VERIFIED.
- `fixtures/multilang` still detects 5+ langs.
- Tests H: `test_h_common_languages_verified`, `test_h_multilang_fixture_still_detects`.

### TESTS_PASS = TRUE
- `python -m pytest -q` → 66 passed (44 legacy + 22 M4).

## Honesty invariants

MAL_EXTENSION_UNAMBIGUOUS = FALSE
MAL_EXTENSION_ALONE_PROVES_MALBOLGE = FALSE
MALBOLGE_PROJECTMAP_SUPPORT = TRUE
MALBOLGE_LINGUIST_SUPPORT = FALSE

These are NOT upgraded by implementation alone:

MALBOLGE_USAGE_GATE_DEMONSTRATED = NOT_DEMONSTRATED
WIDESPREAD_MALBOLGE_ADOPTION = NOT_DEMONSTRATED

Rationale: ProjectMap now can *collect* evidence honestly (ambiguous vs verified vs demonstrated) but Linguist threshold requires `github-linguist/linguist` upstream inclusion + widespread usage across owners/repos. Census is evidence collection, not proof.

## Manual verification (captured 2026-09-02)

```bash
projectmap scan fixtures/ambiguous --sha256
# → ambiguous.mal INFERRED candidate, representative.malbolge VERIFIED

projectmap scan fixtures/ambiguous --external-evidence evidence_demo.json --sha256
# evidence_demo.json contains DEMONSTRATED with matching sha → foo.mal upgraded to DEMONSTRATED

projectmap census fixtures/ambiguous --format both --out ./census-out --external-evidence evidence.json
# → census.json + census.md with total/candidate/verified + per-file sha256

projectmap export --target github --out ./projectmap-output
# → github-linguist-report.json: "unsupported_by_linguist": ["malbolge"]
```

Commands and outputs preserved in `evidence/` (if repo convention) and captured in `docs/STATUS.md`.

## Files changed

- `projectmap/core/evidence.py` (+ DEMONSTRATED)
- `projectmap/core/model.py` (FileEntry sha256 + candidates)
- `projectmap/core/external_evidence.py` (new generic seam)
- `projectmap/detectors/language.py` (ambiguous vs verified split)
- `projectmap/scanners/analyze.py` (resolver + hash)
- `projectmap/exporters/census.py` (new)
- `projectmap/cli/main.py` (scan/inspect/census/export flags)
- `fixtures/ambiguous/*` (new fixture)
- `fixtures/linguist/representative.malbolge` (added)
- `tests/test_malbolge_ambiguity.py` (new 22 tests)
- `tests/conftest.py` (AMBIGUOUS path)
- `README.md`, `docs/PRINCIPLES.md`, `docs/ARCHITECTURE.md`, `docs/STATUS.md`

## Architecture / seam chosen

Generic extension→candidate→external-validator→resolver. Core never imports validator toolchain. Hash-verification required for DEMONSTRATED; stale/conflicting remain visible. Census generic for future ambiguous-language studies.

## Remaining blockers

None for M4. Future work: content-based detection, linguist vendored/generated fields, richer role detection (tracked in STATUS.md TODO).

## Commits (local, not pushed)

To be created as small commits (see git log).
