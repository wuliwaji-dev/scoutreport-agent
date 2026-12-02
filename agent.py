"""ScoutReport Agent — an autonomous multi-step research/report agent.

Pipeline (each stage is a separate, logged step so the run is auditable):
    1. PLANNER   — turns a free-text topic into 3-4 concrete research questions.
    2. RESEARCHER— retrieves the most relevant documents for each question
                   from the local corpus (offline demo mode) using TF-IDF-style
                   term scoring implemented with the standard library only.
    3. ANALYST   — extracts key evidence sentences per question and scores how
                   well each question is covered.
    4. WRITER    — assembles a structured markdown report in which every
                   section cites its sources, plus a confidence note.

No external APIs and no API keys are required: the whole pipeline runs on the
Python standard library so it can be demoed anywhere, offline.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

DATA_PATH = Path(__file__).resolve().parent / "data" / "sample_data.json"

STOPWORDS = {
    "a", "an", "the", "and", "or", "of", "to", "in", "on", "for", "with",
    "is", "are", "was", "were", "be", "by", "at", "as", "it", "its", "that",
    "this", "these", "those", "from", "how", "what", "why", "when", "which",
    "who", "can", "do", "does", "did", "about", "into", "than", "then",
}


def tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9][a-z0-9\-]*", text.lower())
            if t not in STOPWORDS and len(t) > 2]


@dataclass
class Document:
    id: str
    title: str
    text: str
    source: str
    date: str
    tags: list[str]


@dataclass
class Step:
    stage: str
    detail: str


@dataclass
class Evidence:
    question: str
    doc_title: str
    doc_id: str
    source: str
    snippet: str
    score: float


@dataclass
class Report:
    topic: str
    questions: list[str]
    evidence: list[Evidence]
    coverage: dict[str, float]
    steps: list[Step] = field(default_factory=list)
    markdown: str = ""


class Corpus:
    """Tiny TF-IDF index over the bundled documents (standard library only)."""

    def __init__(self, documents: list[Document]):
        self.documents = documents
        self.doc_tokens = {
            d.id: tokenize(d.title + " " + d.text + " " + " ".join(d.tags))
            for d in documents
        }
        df: Counter = Counter()
        for tokens in self.doc_tokens.values():
            df.update(set(tokens))
        n = max(len(documents), 1)
        self.idf = {t: math.log((n + 1) / (c + 1)) + 1.0 for t, c in df.items()}

    def search(self, query: str, top_k: int = 3) -> list[tuple[Document, float]]:
        q = Counter(tokenize(query))
        if not q:
            return []
        scored: list[tuple[Document, float]] = []
        for doc in self.documents:
            counts = Counter(self.doc_tokens[doc.id])
            score = 0.0
            for term, qcount in q.items():
                if term in counts:
                    tf = 1.0 + math.log(counts[term])
                    score += qcount * tf * self.idf.get(term, 1.0)
            # Small boost when the query hits a document's topic tags.
            tag_hits = sum(1 for tag in doc.tags
                           if any(t in tag.replace(" ", "") for t in q))
            score += 0.75 * tag_hits
            if score > 0:
                scored.append((doc, round(score, 3)))
        scored.sort(key=lambda pair: pair[1], reverse=True)
        return scored[:top_k]


def load_corpus(path: Path = DATA_PATH) -> Corpus:
    raw = json.loads(path.read_text(encoding="utf-8"))
    docs = [Document(id=d["id"], title=d["title"], text=d["text"],
                     source=d["source"], date=d["date"], tags=d["topic_tags"])
            for d in raw["documents"]]
    return Corpus(docs)


# --------------------------------------------------------------------------
# Stage 1 — Planner
# --------------------------------------------------------------------------

QUESTION_TEMPLATES = [
    "What is {topic} and why does it matter?",
    "How does {topic} work in practice?",
    "What are the main benefits, risks and limitations of {topic}?",
    "What should a beginner know before getting started with {topic}?",
]


def plan(topic: str) -> list[str]:
    topic = topic.strip().rstrip("?.!").lower()
    return [t.format(topic=topic) for t in QUESTION_TEMPLATES]


# --------------------------------------------------------------------------
# Stage 3 — Analyst helpers
# --------------------------------------------------------------------------

def best_snippet(doc: Document, question: str, max_len: int = 320) -> str:
    """Return the sentence in the document most relevant to the question."""
    sentences = re.split(r"(?<=[.!?])\s+", doc.text)
    q_terms = set(tokenize(question))
    best, best_hits = sentences[0], -1
    for sent in sentences:
        hits = len(q_terms & set(tokenize(sent)))
        if hits > best_hits:
            best, best_hits = sent, hits
    snippet = best.strip()
    return snippet if len(snippet) <= max_len else snippet[:max_len].rsplit(" ", 1)[0] + "…"


# --------------------------------------------------------------------------
# Full pipeline
# --------------------------------------------------------------------------

def run_agent(topic: str, corpus: Corpus | None = None) -> Report:
    corpus = corpus or load_corpus()
    steps: list[Step] = []

    questions = plan(topic)
    steps.append(Step("PLANNER",
                      f"Decomposed '{topic}' into {len(questions)} research questions."))

    topic_terms = set(tokenize(topic))
    evidence: list[Evidence] = []
    coverage: dict[str, float] = {}
    for q in questions:
        hits = corpus.search(q, top_k=3)
        # Honesty filter: a source only counts as evidence for this topic if
        # it actually mentions at least one of the topic's own terms — the
        # shared template words in a question ("how does X work") must not be
        # enough to fake relevance for an off-corpus topic.
        relevant: list[tuple[Document, float]] = []
        matched_terms: set[str] = set()
        for doc, score in hits:
            overlap = topic_terms & set(corpus.doc_tokens[doc.id])
            if overlap:
                relevant.append((doc, score))
                matched_terms |= overlap
        if topic_terms:
            coverage[q] = round(len(matched_terms) / len(topic_terms), 2)
        else:
            coverage[q] = 0.0
        for doc, score in relevant[:2]:  # keep the report focused: top 2
            evidence.append(Evidence(
                question=q, doc_title=doc.title, doc_id=doc.id,
                source=doc.source, snippet=best_snippet(doc, q), score=score))
        steps.append(Step("RESEARCHER",
                          f"Q: '{q}' → {len(relevant)} relevant source(s) retrieved."))
    steps.append(Step("ANALYST",
                      f"Extracted {len(evidence)} evidence snippet(s); "
                      "coverage scored per question."))

    report = Report(topic=topic, questions=questions, evidence=evidence,
                    coverage=coverage, steps=steps)
    report.markdown = render_markdown(report)
    steps.append(Step("WRITER",
                      "Assembled structured report with per-section citations "
                      "and a confidence note."))
    return report


def render_markdown(report: Report) -> str:
    lines = [f"# Research Report: {report.topic.strip().title()}", ""]
    lines.append("_Generated autonomously by ScoutReport Agent "
                 "(plan → retrieve → extract → write). Every claim below is "
                 "tied to a cited source from the working corpus._")
    lines.append("")
    overall = (sum(report.coverage.values()) / len(report.coverage)
               if report.coverage else 0.0)
    lines.append(f"**Overall source coverage: {overall:.0%}** "
                 f"across {len(report.questions)} research questions.")
    lines.append("")
    by_question: dict[str, list[Evidence]] = {}
    for ev in report.evidence:
        by_question.setdefault(ev.question, []).append(ev)
    for i, q in enumerate(report.questions, start=1):
        lines.append(f"## {i}. {q}")
        lines.append("")
        items = by_question.get(q, [])
        if not items:
            lines.append("_No relevant source found in the corpus for this "
                         "question — flagged rather than guessed._")
        for ev in items:
            lines.append(f"- {ev.snippet}  \n"
                         f"  — *{ev.doc_title}* ({ev.source}; match score {ev.score})")
        conf = report.coverage.get(q, 0.0)
        label = "high" if conf >= 0.66 else "medium" if conf >= 0.33 else "low"
        lines.append("")
        lines.append(f"_Confidence for this section: {label} "
                     f"(coverage {conf:.0%})._")
        lines.append("")
    lines.append("## Method & limitations")
    lines.append("")
    lines.append("- Sources come from the agent's working corpus; in demo mode "
                 "this is the bundled sample dataset, so conclusions are only "
                 "as broad as that corpus.")
    lines.append("- Retrieval is lexical (TF-IDF-style scoring), which can miss "
                 "paraphrases; swapping in embedding search is the planned "
                 "upgrade path.")
    lines.append("- Sections with low coverage are explicitly flagged instead "
                 "of being padded with unsupported text.")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    demo = run_agent("AI agents for small businesses")
    print(demo.markdown)
    print("--- run trace ---")
    for s in demo.steps:
        print(f"[{s.stage}] {s.detail}")
