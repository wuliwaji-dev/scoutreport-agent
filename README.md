# ScoutReport Agent 🔎

**An autonomous research agent that turns a topic into a cited, structured report — live in your browser, with zero API keys.**

Give ScoutReport a topic and it runs a full multi-step agent loop on its own:

1. **Planner** — decomposes the topic into concrete research questions.
2. **Researcher** — retrieves the most relevant sources for each question from its working corpus.
3. **Analyst** — extracts the best evidence snippet per source and scores how well each question is actually covered.
4. **Writer** — assembles a structured report where every claim cites its source, each section carries a confidence note, and under-covered sections are *flagged instead of padded with guesses*.

The web UI shows the agent's step-by-step run trace next to the finished report, so anyone can audit *how* the report was produced — not just read the output.

## Why this design

Most "AI research" demos hide a single prompt behind a chat box. ScoutReport is built the opposite way: four narrow, inspectable stages with a hard honesty rule — **a source only counts as evidence if it actually mentions the topic**, and a question with no real source is reported as uncovered rather than answered from thin air. Try it: ask about a topic outside the corpus (e.g. "quantum chromodynamics lattice") and the agent returns 0% coverage with explicit flags instead of a confident-sounding fabrication.

## How to run it

Requires **Python 3.10+**. There is nothing to install — the app uses only the Python standard library.

```bash
# Web app
python3 app.py                 # then open http://127.0.0.1:8000
PORT=8080 python3 app.py       # custom port

# Command-line run (prints the report + run trace)
python3 agent.py
```

**Demo mode (offline):** click "Offline demo" in the UI, or pick any suggested topic chip. The bundled sample corpus (`data/sample_data.json`, 8 short documents) makes the full pipeline run with no network and no keys.

## Architecture

```
            ┌──────────┐   questions   ┌────────────┐   ranked docs
  topic ──► │ PLANNER  │ ────────────► │ RESEARCHER │ ──────────────┐
            └──────────┘               └────────────┘               ▼
                                                     ┌────────────┐  evidence +
                                                     │  ANALYST   │  coverage scores
                                                     └────────────┘
                                                            │
                                                            ▼
   cited markdown report  ◄─────────────────────────  ┌──────────┐
   + run trace (JSON/HTML)                            │  WRITER  │
                                                      └──────────┘
```

- `agent.py` — the agent pipeline (planner, TF-IDF-style retrieval index, analyst, writer) and CLI entry point.
- `app.py` — a standard-library HTTP server (`http.server`) exposing the single-page UI and a JSON API (`POST /api/run`, `GET /api/topics`, `GET /healthz`).
- `data/sample_data.json` — the bundled demo corpus. Swapping this file for a larger document set is the only step needed to research a new domain; a live web-retrieval stage can be dropped into the Researcher stage behind the same interface.

### Retrieval

Documents and queries are tokenised, stopwords removed, and scored with TF-IDF-style term weighting plus a topic-tag boost — implemented from scratch with `math`/`collections` so the demo has no dependencies. Coverage per question = the fraction of the topic's own terms attested in the retrieved sources, which is what powers the honesty flags.

## Third-party components & disclosures

*Required by the Zyrelyx Global AI Hackathon rules: all external components are listed here. The core application code, agent logic, prompts/question templates, sample corpus text, and UI were created by the author during the Dec 1–7, 2026 sprint window.*

| Component | Type | Used for | Licence / terms |
|---|---|---|---|
| Python 3 standard library (`http.server`, `json`, `re`, `math`, `collections`, `dataclasses`, `html`, `pathlib`) | Language runtime / libraries | Web server, retrieval maths, report rendering, UI templating | PSF Licence |
| Bundled sample corpus (`data/sample_data.json`) | Data | Offline demo knowledge base | Original text written for this project (see file header note) |
| System fonts via the CSS `system-ui` stack | UI | Browser-native fonts; nothing is downloaded or embedded | n/a |

**Not used:** no external APIs, no hosted LLM services, no pre-trained model weights, no starter templates, no copied code. There are no API keys to configure because the pipeline is fully self-contained; an optional LLM-backed writer stage is on the roadmap (see the submission notes) and would be disclosed here before use.

## Limitations & roadmap

- Retrieval is lexical, so it can miss paraphrases; embedding-based semantic search is the first planned upgrade.
- The demo corpus is small (8 documents) by design — it proves the loop, the tracing, and the honesty behaviour; production use would point the Researcher at live sources.
- Roadmap: live web retrieval stage, optional LLM synthesis behind the same citation rules, PDF export, and scheduled "watch a topic" runs that diff new reports against previous ones.
