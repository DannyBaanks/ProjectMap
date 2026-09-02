# ProjectMap

**ProjectMap is not an architecture for your project. It is a model of your project.**

ProjectMap is community tooling for making complex repositories easier to
understand. It analyzes a repository and produces a structured representation
of its languages, files, components, roles, capabilities, relations and
architecture — with explicit evidence and confidence, never passing inference
off as fact.

It does not arrive saying "your project must have Core, Registry, Providers
and Adapters because we decided so." It arrives saying: "this is what I could
observe; here is the evidence; these parts are inferred; these others were
declared by the author."

## Status
Early prototype. Local scans only. Read-only by design (the only command that
writes into a repo is `apply`, and only when you ask for it). No cloud, no
network, no LLM dependency. See `docs/` and `evidence/`.

## Stack
Python 3.10+ (stdlib only), pytest for tests.

## Install
```
cd projectmap
pip install -e .
```

## Usage
```
projectmap scan .
projectmap scan ./tests/fixtures/multilang
projectmap scan ./fixtures/ambiguous --sha256
projectmap scan . --external-evidence ./evidence.json   # generic validator seam
projectmap inspect .
projectmap init .
projectmap export --format markdown
projectmap export --target github      # read-only: artefacts en ./projectmap-output/github
projectmap export --target census      # offline census (JSON + Markdown)
projectmap census ./path/to/corpus --format json --out ./census.json
projectmap census ./fixtures/ambiguous --external-evidence ./evidence.json --format both --out ./census-out
projectmap apply --target github --dry-run   # imprime el plan, no escribe nada
projectmap apply --target github       # escribe .gitattributes + reportes en la raiz
projectmap validate .
```

### Ambiguous extensions — Malbolge (M4)

- `.mal` is **ambiguous**: heavily contaminated by unrelated formats/languages.
  `FILE_EXTENSION_IS_MAL = TRUE` does NOT imply `LANGUAGE_IS_MALBOLGE = TRUE`.
  ProjectMap treats `.mal` as `INFERRED` candidate (`extension:ambiguous`), **never** `VERIFIED` by extension alone.
- `.malbolge` is the clean Malbolge extension in ProjectMap → `VERIFIED` candidate (strong extension signal),
  but still distinct from semantic execution evidence.
- Verificar Malbolge semánticamente requiere evidencia adicional:
  - `DECLARED` via manifest (`.projectmap/project.yaml` `file_languages:`)
  - `DEMONSTRATED`/`VERIFIED` via **external validator evidence** (offline JSON, hash-verified).

```
MAL_EXTENSION_UNAMBIGUOUS = FALSE
MAL_EXTENSION_ALONE_PROVES_MALBOLGE = FALSE
MALBOLGE_PROJECTMAP_SUPPORT = TRUE
MALBOLGE_LINGUIST_SUPPORT = FALSE
```

### External validator evidence (generic seam)

ProjectMap Core **no conoce** ninguna toolchain particular (tampoco Bolgang).

```json
{
  "schema": "projectmap.external-language-evidence/1",
  "records": [
    {
      "path": "src/foo.mal",
      "language": "malbolge",
      "verdict": "DEMONSTRATED",
      "source": "malbolge-validator",
      "tool": "example-tool",
      "sha256": "abc...64hex...",
      "details": {"validator": "..."}
    }
  ]
}
```

- Atribuible (`source`/`tool`), verificable por `sha256`
- Stale (hash mismatch) → visible como `UNKNOWN` con claim `stale`, **no** valida silenciosamente
- Conflicto (múltiples records para mismo archivo) → `CONFLICTING` visible, no colapsado a certeza
- Malformado → falla seguro (`external_evidence_errors` en metadata), nunca ejecuta comandos
- Sin `sha256` un `DEMONSTRATED` se degrada a `INFERRED` (no es hash-verificado)

Uso:

```
projectmap scan ./fixtures/ambiguous --external-evidence ./evidence.json --sha256
projectmap census ./corpus --external-evidence ./evidence.json --format both --out ./census-out
```

### Offline census (M4)

Para el experimento H0/H1 (Malbolge usage bajo vs undercount por extensiones ambiguas):

```
total_files_scanned
candidate_files          # .mal ambiguous
verified_files           # VERIFIED/DEMONSTRATED hash-verified
inconclusive_files
rejected_false_positives # stale/rejected external evidence
by_extension
by_language_assessment
unique_repositories / unique_owners  # solo si se provee repo_metadata
per_file: path, extension, candidates, language, confidence, sha256, evidence_sources, reason
```

Export: `projectmap census <corpus> --format json|markdown|both --out <file|dir>`
Éste es **evidence collection, NOT proof of Linguist eligibility**:

```
PROJECTMAP_RECOGNIZES_LANGUAGE != GITHUB_LINGUIST_RECOGNIZES_LANGUAGE
VALID_MALBOLGE_FILE != COUNTS_TOWARD_LINGUIST_USAGE_GATE
MANY_FILES_OWNED_BY_ONE_USER != WIDESPREAD_ADOPTION
```

### GitHub Linguist (M3)
`export --target github` and `apply --target github` generate artifacts GitHub
actually consumes — verified against `github-linguist/linguist` (`docs/overrides.md`
and `lib/linguist/languages.yml`):
- `.gitattributes` with `linguist-language` / `linguist-documentation` — only
  for files whose language/role was **DECLARED** in the manifest. Nothing is
  invented: VERIFIED-by-extension files need no override (Linguist infers the
  same from the same extension).
- Languages GitHub does not know (e.g. malbolge) are reported in
  `github-linguist-report.json` under `unsupported_by_linguist` and never
  written as overrides.
- `language-bar.json` is ProjectMap's **own** report; GitHub does not consume it.
- GitHub only applies `.gitattributes` once it is committed. ProjectMap never
  commits and never pushes.

## Fixtures
- `fixtures/simple/` — one language (control case).
- `fixtures/multilang/` — Python + Rust + C++ + Go (heterogeneous).
- `fixtures/linguist/` — Python/Rust/C++/Java/COBOL + malbolge (`.mal` ambiguous INFERRED + `.malbolge` VERIFIED, unsupported by Linguist) + unknown extension, with a manifest declaring language/role.
- `fixtures/ambiguous/` — `known-python.py` / `representative.malbolge` (VERIFIED candidate, NOT claim of execution) / `ambiguous.mal` / `unrelated-format.mal` (both INFERRED ambiguous) / `unknown.xyz` (UNKNOWN).
- `fixtures/meow/` — link to a real, complex repo (MEOW-ENGINE) used as the
  hard test case. ProjectMap core has zero knowledge of MEOW.

## Design
```
ProjectMap Core
      |
 Project Model
      |
Adapters / Exporters / Scanners / Detectors
      |
 Platforms (local now; GitHub/GitLab future)
```
The core never imports a platform SDK or a specific project. MEOW is only a
motivating example and a fixture.
