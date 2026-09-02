"""Scanner principal: integra fs_scan + detectors + manifest -> ProjectModel.

Lee el repo, NO lo modifica. Produce un ProjectModel reproducible.

Soporta evidencia externa generica (offline) para lenguajes ambiguos:
  extension -> candidate(s) -> manifest DECLARED -> external validator evidence -> assessment final

El core NO conoce toolchains particulares; toda evidencia externa es validada
por hash y permanece visible (conflictos, stale, etc).
"""
from __future__ import annotations

from pathlib import Path

from projectmap.core.evidence import Confidence, Evidence
from projectmap.core.external_evidence import evidences_for_file, load_external_evidence_file, sha256_of_file, verdict_to_confidence
from projectmap.core.manifest import load_manifest
from projectmap.core.model import Component, FileEntry, ProjectModel, Relation
from projectmap.detectors.component import detect_component
from projectmap.detectors.language import candidate_languages, detect_language
from projectmap.detectors.role import detect_role
from projectmap.scanners.fs_scan import scan


def analyze(
    root: str | Path,
    external_evidence: str | Path | dict | None = None,
    compute_sha256: bool = False,
) -> ProjectModel:
    """Analiza read-only y devuelve el ProjectModel. Reproducible.

    external_evidence: path a JSON de evidencia externa, o dict ya cargado con
        {"records": [...]}, o mapping pre-parseado {path: [records]}.
    compute_sha256: si True, calcula sha256 de cada archivo para el modelo/census.
    """
    root_path = Path(root).resolve()
    manifest = load_manifest(root_path)
    scanned = scan(root_path)
    model = ProjectModel(root=str(root_path))

    # --- cargar evidencia externa (generica, no malbolge-specific) ---
    external_by_file: dict[str, list] = {}
    external_load_errors: list[Evidence] = []
    if external_evidence is not None:
        if isinstance(external_evidence, (str, Path)):
            by_file, errs = load_external_evidence_file(external_evidence)
            external_by_file = by_file
            external_load_errors = errs
        elif isinstance(external_evidence, dict) and "records" in external_evidence:
            from projectmap.core.external_evidence import parse_external_evidence_data
            by_file, errs = parse_external_evidence_data(external_evidence, source_hint="external-evidence:dict")
            external_by_file = by_file
            external_load_errors = errs
        elif isinstance(external_evidence, dict):
            # assume already {path: [records]}
            external_by_file = external_evidence  # type: ignore[assignment]
        if external_load_errors:
            # surface load errors as model metadata (visible, no silent failure)
            model.metadata["external_evidence_errors"] = [e.to_dict() for e in external_load_errors]
    if manifest.project_name():
        model.metadata["name"] = manifest.project_name()
    else:
        model.metadata["name"] = root_path.name

    # declaraciones del manifest (overrides)
    decl_lang = manifest.file_languages()
    decl_role = manifest.file_roles()
    decl_comp = manifest.file_components()

    # componentes declarados (vacíos, se rellenan con archivos)
    declared_components: dict[str, Component] = {}
    for c in manifest.components():
        cid = c.get("id") or c.get("name")
        if not cid:
            continue
        declared_components[cid] = Component(
            id=cid, name=c.get("name", cid), role=c.get("role"),
            evidence=[Evidence(claim=f"declared component {cid}", source="manifest",
                               confidence=Confidence.DECLARED)],
        )

    for sp in scanned:
        lang, lang_ev = detect_language(sp, declared=decl_lang)
        role, role_ev = detect_role(sp, lang, declared=decl_role)
        cid, comp_ev = detect_component(sp, str(root_path), declared=decl_comp)

        # candidates for ambiguous extensions (honest provenance)
        cands = tuple(candidate_languages(sp.suffix))

        # sha256 opcional (para census / evidencia externa)
        sha: str | None = None
        needs_sha = compute_sha256 or (sp.path in external_by_file)
        if needs_sha:
            sha = sha256_of_file(root_path / sp.path)

        # evidencia externa generica para este archivo
        extra_evidences: list[Evidence] = []
        final_lang = lang
        if sp.path in external_by_file:
            recs = external_by_file[sp.path]
            ext_evs = evidences_for_file(recs, sha)
            extra_evidences.extend(ext_evs)
            # resolver: upgrade only if valid hash-verified evidence supports it
            # - Nunca sobrescribe DECLARED (manifest tiene prioridad)
            # - Si hay evidencia DEMONSTRATED/VERIFIED valida y no stale, promover
            # - Si ambigua INFERRED y external es DEMONSTRATED, promover
            # - Conflicting/stale/rejected permanecen visibles pero NO promueven
            if lang_ev.confidence != Confidence.DECLARED:
                # buscar el mejor registro valido (no stale)
                from projectmap.core.external_evidence import best_valid_record
                best = best_valid_record(recs, sha)
                if best is not None:
                    best_conf = verdict_to_confidence(best.verdict)
                    # downgrade no-hash demonstrated ya manejado en evidences_for_file
                    if best.sha256 is None and best.verdict.lower() in ("demonstrated", "verified"):
                        best_conf = Confidence.INFERRED
                    # solo promover si confianza >= VERIFIED y hash verificado o INFERRED con declaracion ambigua
                    if best_conf in (Confidence.DEMONSTRATED, Confidence.VERIFIED):
                        # hash must be present for promote to demonstrated/verified
                        if best.sha256 is not None and sha is not None and best.sha256.lower() == sha.lower():
                            final_lang = best.language
                        elif best.sha256 is None:
                            # without hash we do NOT auto-promote to demonstrated/verified (safety)
                            pass
                    # Si external dice rejected/inconclusive, NO cambiar lenguaje, solo dejar evidencia
                    # Si lang era None/unknown y best es cualquier, tambien respetar hash
                # Si multiple valid conflicting, no promover a certeza (evidence CONFLICTING ya visible)
                # detect conflicting evidence among ext_evs
                has_conflicting = any(e.confidence == Confidence.CONFLICTING for e in ext_evs)
                if has_conflicting:
                    # mantener lang original pero evidencia muestra conflicto; final no debe pretender certeza
                    pass

        # evidencia final: deteccion + externa
        all_evidence: tuple[Evidence, ...] = (lang_ev, role_ev, comp_ev, *extra_evidences)

        file = FileEntry(
            path=sp.path,
            language=final_lang,
            role=role,
            component_id=cid,
            evidence=all_evidence,
            sha256=sha,
            candidates=cands,
        )
        model.add_file(file)

        # rellenar componente
        comp = declared_components.get(cid)
        if comp is None:
            comp = Component(id=cid, name=cid, role=None, files=[], evidence=[])
            model.add_component(comp)
            declared_components[cid] = comp
        else:
            if cid not in model.components:
                model.add_component(comp)
        comp.files.append(sp.path)
        # herencia: usar rol del primer archivo detectado si no fue declarado
        if comp.role is None and role is not None:
            comp.role = role
            comp.evidence.append(Evidence(
                claim=f"inferred role from file {sp.path}: {role}",
                source="heuristic", confidence=Confidence.INFERRED))

    # relaciones declaradas en el manifest (prioridad DECLARED)
    for r in manifest.relations():
        src = r.get("from") or r.get("source")
        dst = r.get("to") or r.get("target")
        rtype = r.get("type", "depends_on")
        if src and dst:
            model.add_relation(Relation(
                source=src, target=dst, type=rtype,
                evidence=(Evidence(claim=f"declared relation {src} -> {dst}", source="manifest",
                                   confidence=Confidence.DECLARED),),
            ))

    # relaciones INFERRED por imports (grafo automático). No duplica DECLARED.
    from projectmap.graph.relations import build_relations
    build_relations(model)

    return model
