# ProjectMap — Estado

> Evidence before narrative. Generado 2026-09-02 (M1.1 + M2 + M3 + M4 ambiguous + external evidence + census).

## Architecture
- `projectmap/core/` — ProjectModel, Evidence, Manifest, **external_evidence** (generic seam, no toolchain hardcoded). **NO importa GitHub ni MEOW** (verificado por `tests/test_core_neutral.py`).
- `projectmap/scanners/` — `fs_scan` (read-only) + `analyze` (extension→candidate DECLARED→external validator→final assessment, hash-verified, reproducible).
- `projectmap/detectors/` — language (extensión VERIFIED vs AMBIGUOUS `.mal` INFERRED + `.malbolge` VERIFIED + manifest DECLARED), role, component.
- `projectmap/graph/` — **import extractor** (Python via AST; JS/Go/Rust/Ruby/Java via regex INFERRED) + **relation builder** (imports → components, INFERRED/VERIFIED).
- `projectmap/exporters/` — JSON + Markdown + **census** (offline ambiguous-language study, JSON+MD). Neutral por defecto; `--branding` opt-in.
- `projectmap/adapters/github.py` — **GitHub adapter (M3)**: ARCHITECTURE.md + `.gitattributes` (overrides SOLO con evidencia DECLARED) + language-bar.json (reporte propio) + github-linguist-report.json. Local, sin push, neutral.
- `projectmap/cli/` — scan/inspect/export/apply/validate/**census**. `scan` y `inspect` son read-only; `census` offline; `apply` escribe SOLO si se pide (con `--dry-run`).

## Detection
- **Languages**: por extensión (70+ ext: no-ambiguas VERIFIED, ambiguas `.mal` INFERRED candidate + `.malbolge` VERIFIED) + manifest DECLARED + external validator DEMONSTRATED (hash-verified, generic, no ejecuta comandos). Nunca promoción silenciosa de ambigua a VERIFIED.
- **Roles**: test/tooling/docs/cli/adapter/orchestration por path. INFERRED (excepto manifest).
- **Components**: por directorio top-level. INFERRED.
- **Relations**: DECLARED via manifest + **INFERRED por imports** (grafo automático). Un `import` no prueba arquitectura; es INFERRED salvo AST confirmado (VERIFIED en Python).
- **Honesty invariants**:
  - `MAL_EXTENSION_UNAMBIGUOUS = FALSE`
  - `MAL_EXTENSION_ALONE_PROVES_MALBOLGE = FALSE`
  - `MALBOLGE_PROJECTMAP_SUPPORT = TRUE`
  - `MALBOLGE_LINGUIST_SUPPORT = FALSE`
  - `PROJECTMAP_RECOGNIZES_LANGUAGE != GITHUB_LINGUIST_RECOGNIZES_LANGUAGE`

## Evidence
| Fixtura       | Lenguajes | Relations inferidas        | Estado    |
|---------------|-----------|----------------------------|-----------|
| simple        | 1         | 0                          | VERIFIED  |
| multilang     | 5         | 0 (fixture minimal)       | VERIFIED  |
| relrepo (test) | 1        | 1 (pkg_app -> pkg_core)    | VERIFIED  |
| MEOW-ENGINE   | 28 impl   | múltiples (harness/languages/tests) | VERIFIED |

## M1.1 (bug fixes auditoría)
- **FileEntry.to_dict()** + `ProjectModel.to_dict()` ahora incluyen `files` con evidencia por archivo. **VERIFIED**.
- **Fallback YAML reparado**: soporta listas de dicts (components/relations) sin PyYAML. **VERIFIED** por tests con y sin PyYAML.

## M2 (grafo + GitHub adapter)
- Grafo de imports: Python (AST VERIFIED), JS/TS/Go/Rust/Ruby/Java (regex INFERRED). **VERIFIED**.
- GitHub adapter: `.gitattributes` (Linguist hints), `ARCHITECTURE.md`, `language-bar.json`. Neutral. **VERIFIED**.
- `projectmap export --target github` genera todo local; no hace push.

## M3 (GitHub Linguist integración real)
- Verificado contra `github-linguist/linguist@main` (docs/overrides.md + lib/linguist/languages.yml, 2026-08-15): GitHub SOLO consume `.gitattributes` commiteado con atributos `linguist-*`; los lenguajes fuera de languages.yml se ignoran aunque se declaren.
- **Tabla ProjectMap→Linguist** (60+ lenguajes verificados). Lenguajes esotéricos (malbolge, jajaja, ffi, iesy) → `unsupported_by_linguist`, nunca escritos como override.
- **`.gitattributes` honesto**: overrides SOLO para lenguajes/roles DECLARADOS en manifest (`linguist-language=Nombre` con espacios→guiones, `linguist-documentation`). Los VERIFIED por extensión no se tocan (Linguist infiere lo mismo). Se eliminó el `linguist-generated=true` heurístico de M2 (mentira: json/yaml no son generados).
- **`language-bar.json`** etiquetado como reporte PROPIO de ProjectMap (GitHub no lo consume) — `"source": "projectmap"`.
- **`github-linguist-report.json`**: qué vería GitHub + qué NO consume + `planned_overrides` con evidencia por archivo.
- **`projectmap apply --target github`** escribe en la raíz del repo (con `--dry-run`); nunca commitea ni hace push. **VERIFIED** por `tests/test_github_linguist.py` (11 tests).

## M4 (ambiguous Malbolge + external evidence seam + offline census)
- **`.mal` ambiguous**: `projectmap/detectors/language.py` movió `.mal` de `_EXT_TO_LANG` a `_AMBIGUOUS_EXT_TO_LANG`; `detect_language` ahora devuelve `INFERRED` `extension:ambiguous` (candidate, not verified). **VERIFIED** por `tests/test_malbolge_ambiguity.py` (A).
- **`.malbolge` support**: añadido a `_EXT_TO_LANG` como `VERIFIED` candidate (señal fuerte) pero distinto de prueba semántica. Reconocido consistentemente (F) y reportado como `unsupported_by_linguist` (G) — `github` adapter no emite overrides para malbolge.
- **External validator seam (generic)**: `projectmap/core/external_evidence.py` (schema `projectmap.external-language-evidence/1`, records con `path/language/verdict/source/tool/sha256/details`). Validación atribuible, hash-verificable, stale→`UNKNOWN` + visible, conflicto→`CONFLICTING` visible, malformado→seguro, sin ejecución. Upgrade a `DEMONSTRATED`/`VERIFIED` solo si hash coincide y no hay conflicto. Core no conoce Bolgang (verificado `test_core_neutral`). **VERIFIED** por tests C/D/E.
- **Offline census**: `projectmap/exporters/census.py` + `projectmap census` CLI + `export --target census`. Genera JSON+Markdown con `total/candidate/verified/inconclusive/rejected`, `by_extension`, `by_language_assessment`, `unique_repositories/owners` (solo con metadata explícita), y per-file con `path/extension/candidates/language/confidence/sha256/evidence_sources/reason`. Es evidence collection, NOT Linguist eligibility proof. **VERIFIED** por census tests.
- **Fixtures**: `fixtures/ambiguous/` (known-python.py, representative.malbolge, ambiguous.mal, unrelated-format.mal, unknown.xyz) + `fixtures/linguist/representative.malbolge`. Ningún fixture reclama "valid Malbolge" sin evidence.
- **Docs**: README + PRINCIPLES + ARCHITECTURE actualizados con invariantes `MAL_*`.

## Tests
```
python -m pytest -q   # 66 passed (44 previos + 22 M4)
ruff check .          # All checks passed
```

## Unknown / TODO
- Component detection sigue siendo ingenuo (dir = component). Mejora futura: usar manifests reales del proyecto (Cargo.toml, package.json) — hoy UNKNOWN.
- Role detection más fina (engine vs core) — INFERRED débil.
- content-based language detection (sin extensión) — futuro.
- `linguist-vendored` / `linguist-generated` / `linguist-detectable`: el manifest no tiene campo para declararlos hoy; se emiten solo si se declara rol docs. Futuro: campos `vendored`/`generated` en manifest.
- 5 archivos "unknown" en MEOW (sin extensión) — no inventados.
