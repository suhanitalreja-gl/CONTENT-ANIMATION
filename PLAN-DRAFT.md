# Content Pipeline: plan

Status: FINAL after three rounds of answers. Decisions are in section 2. Items the user will supply are in section 6.

---

## 1. What the pipeline does

```
PHASE 1: KNOWLEDGE
 Excel row (one week)  ->  fill research prompt  ->  OpenAI  ─┐
                                                    Gemini   ─┼─>  research briefs (2 or 3)  ->  reconciliation (OpenAI)  ->  KNOWLEDGE
                                                    Claude   ─┘                                                                 ^
                                              GitHub Actions cron, 3x a week: rerun research + reconcile, open PR ──────────────┘

PHASE 2: CONTENT
 KNOWLEDGE + segment-planning prompt  ->  segment plan  ->  GATE 1 (terminal)
   ->  per segment (parallel): script  ->  Edge TTS voice  ->  SRT  ->  HTML (fixed template)
   ->  automated checks  ->  GATE 2 (terminal)
```

## 2. Decisions

| # | Topic | Decision |
|---|---|---|
| 1 | Language | Python, latest stable; pip (`requirements.txt` or `pyproject.toml` installed with pip) |
| 2 | Models / state | Pydantic models for state and schemas |
| 5 | Excel | One row per week; headings match the field names (Week, Learning outcomes, ...) |
| 6 | Seed material | A program-level prompt template (e.g. GCS, TCs) that is followed across the program |
| 7 | Run scope | One run = one week |
| 8 | Output root | `<program_name>/<week-no>-<name>/` |
| 3 | Research prompt | You will provide it; the skeleton uses a placeholder template |
| 4 | Brief names | `<program_name>/<week-no>-<name>/research/research-brief-<provider>.md` |
| 9 | Brief storage | Local markdown files |
| 18 | Research mode | Deep research; target of $1 per research call, enforced by limits set before the call (max searches / tool calls, max output tokens). Calls always finish; actual cost is logged, and an overrun is logged as a warning |
| 19 | Providers / models | `gpt-6.2-sol`, `gemini-4-carbon`, `claude-opus-5-5`. Grok is dropped. Model ids live in config, not in code |
| 20 | Keys | User is adding them; `.env` currently holds only `OPEN_AI_API_KEY` |
| 26 | Phase 2 steps 3 and 5 | Same step: each segment is built once (script, voice, SRT, HTML) |
| P | Program name | Taken from the Excel file; the user will specify where (file name, sheet or column) |
| 9b | Phase 2 model | `gpt-6.2-sol` writes the segment plan, the narration script and the HTML |
| G | Git / GitHub | User sets up git, `.gitignore` and the GitHub repo |
| 21 | Provider failure | Continue with the briefs that succeeded |
| 23 | Reconciliation model | `gpt-6.2-sol` |
| 24 | KNOWLEDGE format | Old 7-section reconciliation format for now; to be replaced later |
| 10 | CI/CD | GitHub Actions workflow file in the repo |
| 11 | Schedule | Monday, Wednesday, Friday at 09:00 IST = `30 3 * * 1,3,5` (GitHub cron is UTC and can start some minutes late) |
| 12 | Refresh output | Opens a PR for review |
| 13 | Stale segments | Refresh PR flags affected segments and proposes a rebuild |
| 14 | Graph | One LangGraph graph for the whole pipeline |
| 15 | Resume | Yes: checkpointer, resume from last completed node |
| 16 | Gate 1 UI | Terminal |
| 17 | Logging | JSON lines, one file per run, successes and failures, timestamps; retry up to 5 times |
| 22 | Skills files | You will add them once the skeleton is ready; skeleton has an empty `skills/` with loader |
| 25 | Segmentation rules | Live in the segment-planning prompt |
| 27 | Voice (TTS) | Edge TTS; its word timings drive the SRT |
| 28 | HTML | Fixed template, provided by the user; skeleton uses a placeholder |
| 29 | Gate 2 + checks | Yes. Checks for now: scene order, narration rules, subtitle length, visual overlap; updated when skills arrive |

## 3. Technical approach

| Topic | Approach |
|---|---|
| Orchestration | One LangGraph `StateGraph`; nodes are plain functions `state -> partial update` |
| State | Pydantic `PipelineState` with nested models per phase (inputs, briefs, knowledge, plan, segments, gate results) |
| Parallelism | LangGraph `Send` for the research fan-out and the per-segment builds |
| Persistence | SQLite checkpointer, one thread id per `<program>/<week>` run |
| Gates | LangGraph `interrupt()`; the CLI prints the summary and asks approve / reject + notes in the terminal |
| Retries | One retry helper (5 attempts, backoff) around every external call; each attempt logged |
| Logging | `logs/<timestamp>.jsonl` per run: `ts, run_id, node, event, status, attempt, error, cost` |
| Style | Functions first; Pydantic models are the only classes |

## 4. Proposed repo layout

```
content-pipeline/
  pyproject.toml / requirements.txt
  .env.example
  .github/workflows/knowledge-refresh.yml
  src/pipeline/
    core/        state.py  logging.py  retry.py  config.py  cost.py  checkpoint.py
                 llm/  openai_client.py  gemini_client.py  claude_client.py
    phase1_knowledge/
      utils.py               # week-cell parsing, output paths, KNOWLEDGE diff, stale-segment check
      step1_intake/          intake.py                  (Excel row -> inputs)
      step2_research/        research.py  template.md   (research prompt + parallel provider calls)
      step3_reconcile/       reconcile.py template.md   (briefs -> KNOWLEDGE)
      step4_refresh/         refresh.py                 (scheduled redo + diff + stale flags)
    phase2_content/
      utils.py               # plan/script rendering, voice, subtitles, HTML assembly, checks, review sheet
      step1_plan/            plan.py  template.md        (segment plan + Gate 1)
      step2_build/           build.py template.md        (script -> voice -> SRT -> HTML, parallel per segment)
      step3_review/          review.py                   (automated checks + Gate 2)
    graph.py
    cli.py           # run | resume | refresh
  templates/html/    # fixed player template (user supplies)
  skills/            # added later
  <program_name>/<week-no>-<name>/     # outputs
    inputs.json
    research/   research-prompt.md  research-brief-<provider>.md
    knowledge/  knowledge.md
    plan/       segment-plan.md  gate1.json
    segments/segment-01/  video.html  script.md  captions.srt  voice.mp3
    review/     checks.json  gate2.json
    logs/       <timestamp>.jsonl
  tests/
```

## 5. Known limits

1. The $1 target is an estimate, not a hard stop: providers bill while a call runs, so a call can overrun. Overruns are logged.
2. The Claude API has no single deep-research endpoint; Claude research is Opus with the web search tool in a loop, capped by a maximum number of searches.
3. The refresh Action has no access to the local checkpointer; it reads the committed `inputs.json` and `knowledge/knowledge.md`, so those must be committed. API keys go in GitHub secrets.
4. The OpenAI SDK expects `OPENAI_API_KEY`; config maps `OPEN_AI_API_KEY` to it unless the name is changed.

## 6. Supplied later by the user (skeleton ships placeholders)

- Research prompt template
- Fixed HTML player template
- Skills files (script writing, scene, design rules); checks are updated when they arrive
- Where the program name sits in the Excel file
- Anthropic and Gemini API keys in `.env`; git, `.gitignore` and the GitHub repo
