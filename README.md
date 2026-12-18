# Content Pipeline

Excel row (one week) -> research prompt -> OpenAI + Gemini + Claude research briefs -> reconciled KNOWLEDGE
-> segment plan -> **Gate 1** -> per-segment script, Edge TTS voice, SRT, HTML -> automated checks -> **Gate 2**.

One LangGraph graph (`src/pipeline/graph.py`); state is Pydantic (`core/state.py`); failures are logged as
timestamped JSON lines to `<program>/<week>/logs/<run-id>.jsonl`.

## Setup

```
pip install -r requirements.txt
pip install -e .
python -m playwright install chromium     # for the visual-overlap check
cp .env.example .env                      # then fill in the three API keys
```

## Use

```
content-pipeline run --excel programs/program.xlsx --week 3
content-pipeline resume --run-id <id>     # after a failure, continues from the last good step
content-pipeline refresh                  # redo research + KNOWLEDGE for config refresh.weeks (CI runs this)
pytest
```

## Layout

```
config/pipeline.yaml            all settings: models, cost target, voice, checks, refresh weeks
src/pipeline/core/              state, logging, retry, config, cost, skills loader, LLM clients
src/pipeline/phase1_knowledge/  step1_intake, step2_research, step3_reconcile, step4_refresh, utils.py
src/pipeline/phase2_content/    step1_plan (+Gate 1), step2_build, step3_review (+Gate 2), utils.py
templates/html/segment.html     PLACEHOLDER player: replace with the fixed template
skills/                         drop skills .md files here; they are added to the build prompt
.github/workflows/              knowledge-refresh.yml (Mon/Wed/Fri 09:00 IST, opens a PR)
```

## Placeholders to replace

- `phase1_knowledge/step2_research/template.md` research prompt
- `phase1_knowledge/step3_reconcile/template.md` the 7-section reconciliation format
- `phase2_content/step1_plan/template.md` and `step2_build/template.md`
- `templates/html/segment.html` fixed HTML template
- `skills/*.md`, then update `checks:` in `config/pipeline.yaml`
- `program_name` source and `prices` for OpenAI/Gemini in `config/pipeline.yaml`
