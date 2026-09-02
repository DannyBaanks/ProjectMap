# ambiguous fixture — evidence before narrative

This fixture tests ambiguous extension handling.

- `known-python.py` — unambiguous Python (VERIFIED)
- `representative.malbolge` — Malbolge candidate via `.malbolge` (strong signal, VERIFIED as candidate; NOT claim of semantic execution proof)
- `ambiguous.mal` — ambiguous `.mal` (INFERRED candidate, NOT VERIFIED)
- `unrelated-format.mal` — same `.mal` but content is unrelated XML (tests that extension alone does not prove Malbolge)
- `unknown.xyz` — unknown extension (UNKNOWN)

No file here is claimed "valid Malbolge" with execution proof. The `.malbolge` file is a
representative sample, not a demonstrated valid program. Validity requires external validator
evidence with hash verification.

See docs/ for `.mal` ambiguity rules.
