"""CLI: projectmap scan/init/inspect/export/validate.

`scan` y `inspect` son read-only. `init` y `export` escriben, sólo cuando se pide.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from projectmap.exporters.writers import to_json, to_markdown
from projectmap.scanners.analyze import analyze


def _cmd_scan(args: argparse.Namespace) -> int:
    model = analyze(args.path, external_evidence=args.external_evidence, compute_sha256=args.sha256)
    print(to_json(model))
    return 0


def _cmd_inspect(args: argparse.Namespace) -> int:
    """Inspección humana read-only: lenguajes y componentes."""
    model = analyze(args.path, external_evidence=args.external_evidence, compute_sha256=args.sha256)
    print("Project:", model.metadata.get("name", "?"))
    print()
    print("Languages:")
    for name, lang in sorted(model.languages.items()):
        print(f"  {name:14} {lang.file_count}")
    print()
    print("Components:")
    for cid, c in sorted(model.components.items()):
        print(f"  {cid:14} role={c.role or '-'}  files={len(c.files)}")
    if model.relations:
        print()
        print("Relations:")
        for r in model.relations:
            print(f"  {r.source} -> {r.target}  ({r.type})")
    print()
    print(f"Total files: {len(model.files)}")
    if args.external_evidence:
        print(f"External evidence: {args.external_evidence}")
    return 0


def _cmd_census(args: argparse.Namespace) -> int:
    """Offline language census (generic ambiguous-language study)."""
    import json
    from projectmap.exporters.census import census_to_markdown, run_census

    census = run_census(
        args.path,
        external_evidence=args.external_evidence,
        repo_metadata_path=args.repo_metadata,
        compute_sha256=not args.no_sha256,
    )
    out = Path(args.out) if args.out else None
    fmt = args.format
    if fmt in ("json", "both"):
        js = json.dumps(census, indent=2, sort_keys=True, ensure_ascii=False)
        if out:
            # if out is dir or ends with .json
            if out.suffix == ".json":
                out.write_text(js, encoding="utf-8")
                print(f"census JSON -> {out}")
            else:
                out.mkdir(parents=True, exist_ok=True)
                p = out / "census.json"
                p.write_text(js, encoding="utf-8")
                print(f"census JSON -> {p}")
        else:
            print(js)
    if fmt in ("markdown", "md", "both"):
        md = census_to_markdown(census, title=f"Census: {Path(args.path).name}")
        if out:
            if out.suffix in (".md", ".markdown"):
                out.write_text(md, encoding="utf-8")
                print(f"census Markdown -> {out}")
            else:
                # both case: out is dir, already wrote json
                base = out if out.is_dir() else out.parent
                # if we already used out as file for json, handle
                if out.suffix == ".json":
                    p = out.with_suffix(".md")
                    p.write_text(md, encoding="utf-8")
                    print(f"census Markdown -> {p}")
                else:
                    base.mkdir(parents=True, exist_ok=True)
                    p = base / "census.md"
                    p.write_text(md, encoding="utf-8")
                    print(f"census Markdown -> {p}")
        else:
            # if json already printed, separate
            if fmt == "both":
                print("\n--- MARKDOWN ---\n")
            print(md)
    return 0


def _cmd_init(args: argparse.Namespace) -> int:
    """Crea .projectmap/project.yamlvacío, sin destruir nada existente."""
    root = Path(args.path).resolve()
    pm = root / ".projectmap"
    pm.mkdir(parents=True, exist_ok=True)
    manifest = pm / "project.yaml"
    if manifest.exists() and not args.force:
        print(f"ya existe: {manifest}  (use --force para sobrescribir)", file=sys.stderr)
        return 1
    stub = (
        "# ProjectMap manifest (optional). Edit by hand.\n"
        f"project:\n  name: {root.name}\n\n"
        "# components:\n#   - id: core\n#     role: engine\n\n"
        "# relations:\n#   - from: orchestration\n#     to: core\n#     type: invokes\n\n"
        "# file_languages:\n#   \"path/to/file\": python\n\n"
        "# file_roles:\n#   \"path/to/file\": test\n\n"
        "# file_components:\n#   \"path/to/file\": core\n"
    )
    manifest.write_text(stub, encoding="utf-8")
    print(f"created: {manifest}")
    return 0


def _cmd_export(args: argparse.Namespace) -> int:
    """Genera artefactos locales. No hace push. Neutral por defecto."""
    model = analyze(args.path, external_evidence=args.external_evidence, compute_sha256=args.sha256)
    out_dir = Path(args.out or "projectmap-output")
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.format == "json" or args.format == "all":
        (out_dir / "projectmap.json").write_text(to_json(model), encoding="utf-8")
    if args.format in ("markdown", "md", "all"):
        (out_dir / "ARCHITECTURE_REPORT.md").write_text(
            to_markdown(model, branding=args.branding), encoding="utf-8")
    if args.target == "github":
        from projectmap.adapters.github import emit_github_artifacts
        gh_dir = out_dir / "github"
        emit_github_artifacts(gh_dir, model, branding=args.branding)
    elif args.target == "census":
        from projectmap.exporters.census import census_to_markdown, generate_census
        census = generate_census(model)
        (out_dir / "census.json").write_text(
            __import__("json").dumps(census, indent=2, sort_keys=True, ensure_ascii=False), encoding="utf-8")
        (out_dir / "census.md").write_text(census_to_markdown(census), encoding="utf-8")
    print(f"exported -> {out_dir}")
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    """Valida reproducibilidad: mismo input -> mismo output (salvo timestamps)."""
    m1 = analyze(args.path)
    m2 = analyze(args.path)
    if to_json(m1) == to_json(m2):
        print("OK: reproducible")
        return 0
    print("FAIL: scan no es reproducible", file=sys.stderr)
    return 2


def _cmd_apply(args: argparse.Namespace) -> int:
    """Aplica artefactos en la raíz del repo. Escribe (salvo --dry-run).
    Nunca commitea ni hace push."""
    model = analyze(args.path)
    if args.target == "github":
        from projectmap.adapters.github import apply_github_artifacts
        plan = apply_github_artifacts(args.path, model, dry_run=args.dry_run)
        for action, rel, note in plan:
            print(f"{action:12} {rel}  ({note})")
        if args.dry_run:
            print("dry-run: nada fue escrito")
        else:
            print("escrito en la raiz del repo. GitHub solo aplica .gitattributes "
                  "tras commit; ProjectMap no commitea ni hace push.")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="projectmap",
                                description="Model your project's architecture (read-only).")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("scan", help="read-only scan -> JSON to stdout")
    sp.add_argument("path")
    sp.add_argument("--external-evidence", default=None, help="path to external language evidence JSON (offline, generic)")
    sp.add_argument("--sha256", action="store_true", help="compute sha256 per file")
    sp.set_defaults(func=_cmd_scan)

    sp = sub.add_parser("inspect", help="read-only human inspection")
    sp.add_argument("path")
    sp.add_argument("--external-evidence", default=None, help="path to external language evidence JSON")
    sp.add_argument("--sha256", action="store_true", help="compute sha256 per file")
    sp.set_defaults(func=_cmd_inspect)

    sp = sub.add_parser("init", help="create .projectmap/project.yaml (no overwrite)")
    sp.add_argument("path")
    sp.add_argument("--force", action="store_true")
    sp.set_defaults(func=_cmd_init)

    sp = sub.add_parser("export", help="generate local artefacts")
    sp.add_argument("path")
    sp.add_argument("--format", choices=["json", "markdown", "md", "all"], default="markdown")
    sp.add_argument("--out", default="projectmap-output")
    sp.add_argument("--target", choices=["github", "census"], default=None)
    sp.add_argument("--external-evidence", default=None, help="path to external language evidence JSON")
    sp.add_argument("--sha256", action="store_true", help="compute sha256 per file")
    sp.add_argument("--branding", action="store_true", help="show ProjectMap attribution (default off)")
    sp.set_defaults(func=_cmd_export)

    sp = sub.add_parser("apply", help="apply local artefacts into the repo root (writes!)")
    sp.add_argument("path")
    sp.add_argument("--target", choices=["github"], default="github")
    sp.add_argument("--dry-run", action="store_true", help="print plan, write nothing")
    sp.set_defaults(func=_cmd_apply)

    sp = sub.add_parser("validate", help="verify reproducibility")
    sp.add_argument("path")
    sp.set_defaults(func=_cmd_validate)

    sp = sub.add_parser("census", help="offline language census (generic ambiguous-language study)")
    sp.add_argument("path", help="root of corpus already downloaded")
    sp.add_argument("--external-evidence", default=None, help="path to external language evidence JSON")
    sp.add_argument("--repo-metadata", default=None, help="path to JSON mapping path-> {owner,repo}")
    sp.add_argument("--out", default=None, help="output file or dir (default stdout)")
    sp.add_argument("--format", choices=["json", "markdown", "md", "both"], default="json")
    sp.add_argument("--no-sha256", action="store_true", help="skip sha256 computation")
    sp.set_defaults(func=_cmd_census)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
