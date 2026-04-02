# harmonic-reasoner

`harmonic-reasoner` is an interpretable harmonic-analysis toolkit for symbolic scores. It reads MusicXML, slices the score in time, scores chord candidates with named heuristics, decodes a harmonic path, and exports analysis artifacts that are easy to inspect or extend.

The project is designed for tonal symbolic music and is especially comfortable on clean common-practice textures, but it is not limited to Bach-chorale-like writing. It is strongest when the score is structurally legible enough for harmonic study and intentionally keeps the core pipeline readable rather than opaque.

One of the main use cases is study: getting a quick harmonic read of a score with chord labels and Roman numerals, then pairing that with short wording about function, tension, arrival, prolongation, and local key so the analysis is easier to follow musically.

## Current Capabilities

- symbolic harmonic analysis from MusicXML
- fixed-global-key and joint local-key decoding
- Roman numerals, chord labels, inversions, confidence, and score breakdowns
- optional Markdown/CSV/JSON exports
- MuseScore-friendly annotated MusicXML export
- optional OpenAI interpretation spans on top of the symbolic analysis
- optional global-story summaries aligned back to score regions

## What It Does Not Try To Do

- OMR or PDF-to-score conversion
- broad late-Romantic or highly chromatic coverage
- full non-chord-tone parsing
- learned harmonic labeling

## Project Layout

```text
harmonic-reasoner/
  README.md
  pyproject.toml
  config.example.toml
  data/
    sample_scores/
    downloaded_scores/
  examples/
  src/harmonic_reasoner/
  tests/
  outputs/
```

`outputs/` is treated as local scratch space. It is ignored by git and can be safely regenerated.

## MuseScore Preview

Here is a real excerpt exported by the project and opened in MuseScore, showing what the annotations look like in context on a single system:

<img src="docs/assets/effect_demo.png" alt="MuseScore screenshot of an annotated tonal score line with chord symbols, Roman numerals, local-key labels, and a story summary." width="960" />

This preview comes from the annotated `bwv1.6` export. It shows the study-oriented effect of the tool: the original notation stays intact, while chord labels, Roman numerals, local-key cues, and short functional wording are added as readable overlays.

## Setup

Install with `uv`:

```bash
uv sync
```

See the CLI surface:

```bash
uv run harmonic-reasoner --help
```

## Common Commands

Analyze a score and write JSON, CSV, and Markdown:

```bash
uv run harmonic-reasoner analyze \
  data/sample_scores/simple_progression.musicxml \
  --key C \
  --out outputs/basic_demo
```

Analyze with the joint local-key decoder:

```bash
uv run harmonic-reasoner analyze \
  data/sample_scores/modulating_progression.musicxml \
  --key C \
  --local-keys \
  --out outputs/local_keys_demo
```

Print per-slice explanations to the terminal:

```bash
uv run harmonic-reasoner explain \
  data/sample_scores/simple_progression.musicxml \
  --key C
```

Analyze a few Bach chorales from the local `music21` corpus:

```bash
uv run harmonic-reasoner analyze-corpus --bach-demo --limit 3 --local-keys
```

Export an annotated MusicXML file for MuseScore:

```bash
uv run harmonic-reasoner export-musescore \
  data/sample_scores/simple_progression.musicxml \
  --key C \
  --changes-only \
  --out outputs/musescore_demo
```

Build a structural harmonic story:

```bash
uv run harmonic-reasoner build-story \
  data/sample_scores/modulating_progression.musicxml \
  --key C \
  --local-keys \
  --annotate-score \
  --out outputs/story_demo
```

Run the small local demos:

```bash
uv run python examples/demo.py
uv run python examples/local_key_demo.py
```

## Output Files

`analyze` writes:

- `{stem}.analysis.json`
- `{stem}.analysis.csv`
- `{stem}.report.md`

`interpret` writes:

- `{stem}.interpretation.json`
- `{stem}.interpretation.md`
- `{stem}.analysis_with_interpretation.json`

`build-story` writes:

- `{stem}.story.json`
- `{stem}.story.md`
- `{stem}.story.sidecar.json`
- `{stem}.annotated.musicxml` when `--annotate-score` is enabled

`export-musescore` writes:

- `{stem}.annotated.musicxml`

## OpenAI-Powered Interpretation

The interpretation layer is optional. The symbolic analyzer works without an API key; only `interpret` and `build-story --mode openai` need one.

Set your key in the shell before running interpretation commands:

```bash
export OPENAI_API_KEY=your_key_here
```

Example:

```bash
uv run harmonic-reasoner interpret \
  data/sample_scores/simple_progression.musicxml \
  --key C \
  --local-keys \
  --mode detailed \
  --out outputs/interpret_demo
```

For local safety:

- keep secrets in your shell environment or an untracked local `.env`
- do not hard-code API keys into source files
- `.env*`, `*.key`, and `*.pem` are ignored by git in this repo

## Design Notes

The symbolic pipeline is intentionally modular:

1. parse MusicXML into note events
2. build time slices
3. generate chord candidates
4. score candidates with interpretable heuristics
5. decode a best path
6. Romanize the chosen harmony
7. export machine-readable and human-readable artifacts

When `--local-keys` is enabled, the decoder tracks `(local_key, chord)` states instead of only a single global key, which gives local key regions and Roman numerals relative to those regions.

## Verification

The intended local checks are:

```bash
uv run harmonic-reasoner --help
uv run pytest -q
```
