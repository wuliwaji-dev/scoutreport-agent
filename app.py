"""ScoutReport Agent — web UI.

Run:  python3 app.py            (then open http://127.0.0.1:8000)
      PORT=8080 python3 app.py  (custom port)

Standard library only — no pip installs, no API keys, works offline.
Endpoints:
    GET  /            single-page UI
    GET  /api/topics  suggested demo topics
    POST /api/run     {"topic": "..."} -> full agent run as JSON
"""

from __future__ import annotations

import html
import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from agent import load_corpus, run_agent

CORPUS = load_corpus()

DEMO_TOPICS = [
    "AI agents for small businesses",
    "Retrieval-augmented generation",
    "Singapore SME digital adoption",
    "Evaluating AI agent reliability",
    "Mass spectrometry molecule identification",
    "Free GPU computing for students",
]

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ScoutReport Agent</title>
<style>
  body { font-family: system-ui, sans-serif; margin: 2rem auto; max-width: 880px;
         padding: 0 1rem; background: #0f172a; color: #e2e8f0; }
  h1 { font-size: 1.6rem; margin-bottom: .2rem; }
  .sub { color: #94a3b8; margin-top: 0; }
  .row { display: flex; gap: .5rem; flex-wrap: wrap; margin: 1rem 0; }
  input { flex: 1; min-width: 240px; padding: .6rem; border-radius: .5rem;
          border: 1px solid #334155; background: #1e293b; color: #e2e8f0; }
  button { padding: .6rem 1rem; border-radius: .5rem; border: 0; cursor: pointer;
           background: #38bdf8; color: #082f49; font-weight: 600; }
  button.secondary { background: #334155; color: #e2e8f0; }
  .card { background: #1e293b; border: 1px solid #334155; border-radius: .75rem;
          padding: 1rem 1.25rem; margin: 1rem 0; }
  .trace li { margin: .25rem 0; }
  .stage { color: #38bdf8; font-weight: 700; }
  #report h1 { font-size: 1.3rem; } #report h2 { font-size: 1.1rem; margin-top: 1.2rem; }
  #report em { color: #94a3b8; }
  .err { color: #f87171; }
</style>
</head>
<body>
<h1>🔎 ScoutReport Agent</h1>
<p class="sub">An autonomous research agent: give it a topic and it plans its own
research questions, retrieves sources, extracts evidence and writes a cited report —
live, in your browser, with no API keys.</p>

<div class="row">
  <input id="topic" placeholder="e.g. AI agents for small businesses" value="AI agents for small businesses">
  <button id="run">Run agent</button>
  <button id="demo" class="secondary">Offline demo</button>
</div>
<div class="row" id="chips"></div>

<div class="card" id="traceCard" hidden>
  <h3>Agent run trace</h3>
  <ul class="trace" id="trace"></ul>
</div>
<div class="card" id="reportCard" hidden>
  <div id="report"></div>
</div>
<p class="err" id="err"></p>

<script>
const chips = document.getElementById('chips');
fetch('/api/topics').then(r => r.json()).then(({topics}) => {
  topics.forEach(t => {
    const b = document.createElement('button');
    b.className = 'secondary'; b.textContent = t;
    b.onclick = () => { document.getElementById('topic').value = t; run(); };
    chips.appendChild(b);
  });
});
async function run() {
  const topic = document.getElementById('topic').value.trim();
  const err = document.getElementById('err'); err.textContent = '';
  if (!topic) { err.textContent = 'Please enter a topic.'; return; }
  const res = await fetch('/api/run', {method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({topic})});
  if (!res.ok) { err.textContent = 'Agent run failed: ' + res.status; return; }
  const data = await res.json();
  const trace = document.getElementById('trace'); trace.innerHTML = '';
  data.steps.forEach(s => {
    const li = document.createElement('li');
    li.innerHTML = '<span class="stage">' + s.stage + '</span> — ' +
      s.detail.replace(/</g, '&lt;');
    trace.appendChild(li);
  });
  document.getElementById('traceCard').hidden = false;
  document.getElementById('report').innerHTML = data.html;
  document.getElementById('reportCard').hidden = false;
}
document.getElementById('run').onclick = run;
document.getElementById('demo').onclick = () => {
  document.getElementById('topic').value = 'AI agents for small businesses'; run();
};
</script>
</body>
</html>
"""


def md_to_html(md: str) -> str:
    """Minimal, safe markdown subset -> HTML for the report view."""
    out: list[str] = []
    in_list = False
    for raw in md.splitlines():
        line = raw.rstrip()
        if line.startswith("- "):
            if not in_list:
                out.append("<ul>"); in_list = True
            item = line[2:]
            item = re.sub(r"\*(.+?)\*", r"<em>\1</em>", html.escape(item))
            out.append(f"<li>{item}</li>")
            continue
        if in_list:
            out.append("</ul>"); in_list = False
        if line.startswith("# "):
            out.append(f"<h1>{html.escape(line[2:])}</h1>")
        elif line.startswith("## "):
            out.append(f"<h2>{html.escape(line[3:])}</h2>")
        elif not line.strip():
            continue
        else:
            text = html.escape(line)
            text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
            text = re.sub(r"\*(.+?)\*", r"<em>\1</em>", text)
            text = re.sub(r"_(.+?)_", r"<em>\1</em>", text)
            out.append(f"<p>{text}</p>")
    if in_list:
        out.append("</ul>")
    return "\n".join(out)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep the console quiet
        pass

    def _send(self, code: int, body: str, content_type: str):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/":
            self._send(200, PAGE, "text/html; charset=utf-8")
        elif self.path == "/api/topics":
            self._send(200, json.dumps({"topics": DEMO_TOPICS}),
                       "application/json")
        elif self.path == "/healthz":
            self._send(200, json.dumps({"ok": True,
                                        "documents": len(CORPUS.documents)}),
                       "application/json")
        else:
            self._send(404, "not found", "text/plain")

    def do_POST(self):
        if self.path != "/api/run":
            self._send(404, "not found", "text/plain")
            return
        length = int(self.headers.get("Content-Length", 0))
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
            topic = str(payload.get("topic", "")).strip()
        except (ValueError, TypeError):
            topic = ""
        if not topic:
            self._send(400, json.dumps({"error": "topic is required"}),
                       "application/json")
            return
        report = run_agent(topic, CORPUS)
        body = {
            "topic": report.topic,
            "questions": report.questions,
            "coverage": report.coverage,
            "steps": [{"stage": s.stage, "detail": s.detail}
                      for s in report.steps],
            "markdown": report.markdown,
            "html": md_to_html(report.markdown),
        }
        self._send(200, json.dumps(body), "application/json")


def main():
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"ScoutReport Agent running at http://127.0.0.1:{port} "
          f"({len(CORPUS.documents)} documents in corpus)")
    server.serve_forever()


if __name__ == "__main__":
    main()
