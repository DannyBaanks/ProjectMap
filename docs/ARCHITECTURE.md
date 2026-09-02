# ARCHITECTURE — ProjectMap

## Principio
**ProjectMap is not an architecture for your project. It is a model of your project.**

No llega dictando "tu proyecto debe tener Core/Registry/Adapters". Llega diciendo:
"esto es lo que pude observar; aquí está la evidencia; esto es inferido; esto fue
declarado por el autor."

## Flujo
```
REPO DEL USUARIO
      |  read-only
      v
 PROJECTMAP
      |
      +---> Project Model  ---> Exporters (JSON/Markdown/GitHub artefacts)
      |
      +---> NO modifica código, NO renombra, NO instala nada en el repo,
            NO requiere que el repo dependa de ProjectMap, NO deja marca.
```

`projectmap scan repo/` es **read-only**. El repo queda exactamente igual.

## Capas
```
core/        project model, contracts, evidence — NO conoce GitHub ni MEOW
             + external_evidence seam (genérico, valida hash, no ejecuta)
scanners/    recorre el repo (read-only) y recolecta signals
             analyze: extension -> candidate(s) -> manifest DECLARED -> external validator -> assessment final
detectors/   language / role / component detection (heurísticas + manifest)
             language: tabla VERIFIED vs AMBIGUOUS (.mal INFERRED, .malbolge VERIFIED)
graph/       relations entre componentes
exporters/   json / markdown / github artefacts / census (offline)
cli/         comandos scan/inspect/export/apply/validate/census
adapters/    github (local), census — el core no los importa
```

## Lenguaje ambiguo (generic seam)

```
ExtensionDetector
      ↓
candidate languages (INFERRED si ambigua)

optional ContentDetector / EvidenceProvider
      ↓
evidence records

optional ExternalValidatorEvidence (offline JSON, hash-verified)
      ↓
evidence records (stale → UNKNOWN, conflicting → CONFLICTING, valid → DEMONSTRATED/VERIFIED)

Resolver
      ↓
final language assessment + confidence + provenance
```

- El core NO hardcodea Bolgang ni ninguna toolchain: `external_evidence` es JSON genérico.
- `.mal` nunca se promueve a VERIFIED solo por extensión; `.malbolge` es señal fuerte VERIFIED pero
  distinta de prueba semántica (`DEMONSTRATED` requiere validator hash-verified).
- Census offline (`projectmap census`) consume corpus ya descargado + evidencia externa opcional;
  genera `total_files_scanned / candidate_files / verified_files / inconclusive / rejected`
  con `by_extension`, `by_language_assessment`, `sha256` por archivo. Es evidence collection,
  NOT proof of Linguist eligibility.

## Dependencia
La dependencia SIEMPRE apunta hacia afuera:
```
ProjectMap Core -> Project Model -> Adapters -> Platforms
```
NUNCA al revés. El core no importa un SDK de GitHub ni código de MEOW.

## Plataforma
El core funciona sin GitHub. El adapter de GitHub (futuro) produce artefactos
locales (`.gitattributes`, reportes, badges) sólo cuando el usuario lo pide
explícitamente con `projectmap export --target github`. No hace push solo.

## Privacidad
Todo es local en el MVP. No se envía el código a ningún servidor.
"Lee → interpreta → genera → se va."
