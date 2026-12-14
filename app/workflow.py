import re
import sqlite3
from typing import Literal, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from app.agents import draft_guide
from app.context import curate_context


class GuideState(TypedDict, total=False):
    job_id: str
    source: str
    topic: str
    audience: str
    curated_context: str
    outline: str
    draft: str
    critique: str
    revision_count: int
    approval_status: str


def build_workflow(checkpoint_path: str):
    connection = sqlite3.connect(checkpoint_path, check_same_thread=False)
    checkpointer = SqliteSaver(connection)
    checkpointer.setup()

    def curate(state: GuideState) -> dict:
        context = curate_context(state["source"], state["topic"])
        headings = [line.lstrip("# ").strip() for line in context.splitlines() if line.startswith("#")]
        sections = headings[:4] or [state["topic"]]
        while len(sections) < 3:
            sections.append(["Core ideas", "Applying the concepts", "Review"][len(sections)])
        outline = "\n".join(f"- {section}" for section in sections[:4])
        return {"curated_context": context, "outline": outline}

    def draft(state: GuideState) -> dict:
        text = draft_guide(
            state["topic"],
            state["audience"],
            state["curated_context"],
            state["outline"],
            state.get("critique"),
        )
        return {"draft": text, "approval_status": "drafting"}

    def evaluate(state: GuideState) -> dict:
        draft_text = state["draft"]
        issues = []
        if len([line for line in draft_text.splitlines() if line.startswith("## ")]) < 3:
            issues.append("Use at least three clearly titled study sections.")
        if draft_text.count("```") % 2:
            issues.append("Close every fenced code block.")
        if not state["curated_context"].strip() or not draft_text.strip():
            issues.append("The guide must include relevant source context.")
        else:
            stop_words = {
                "about", "after", "also", "and", "are", "because", "been", "before", "being",
                "between", "could", "from", "have", "into", "more", "most", "only", "other",
                "should", "some", "than", "that", "their", "there", "these", "they", "this",
                "through", "under", "very", "what", "when", "where", "which", "while", "with",
                "would", "your",
            }
            source_terms = {
                word.lower()
                for word in re.findall(r"\b[\w+#.-]+\b", state["curated_context"])
                if len(word) >= 4 and word.lower() not in stop_words
            }
            unsupported_lines = []
            for line in draft_text.splitlines():
                candidate = line.strip()
                if (
                    not candidate
                    or candidate.startswith(("#", ">", "```", "**"))
                    or candidate.endswith("?")
                ):
                    continue
                terms = {
                    word.lower()
                    for word in re.findall(r"\b[\w+#.-]+\b", candidate)
                    if len(word) >= 4 and word.lower() not in stop_words
                }
                if len(terms) >= 4 and source_terms.isdisjoint(terms):
                    unsupported_lines.append(candidate)
            if unsupported_lines:
                issues.append(
                    "Some factual-looking lines do not share key terms with the source context; "
                    "revise them to cite or quote the supplied notes."
                )
        if issues:
            return {
                "critique": " ".join(issues),
                "revision_count": state.get("revision_count", 0) + 1,
                "approval_status": "drafting",
            }
        return {"critique": "", "approval_status": "reviewing"}

    def route_after_evaluation(state: GuideState) -> Literal["draft", "human_review"]:
        if state.get("critique") and state.get("revision_count", 0) < 2:
            return "draft"
        return "human_review"

    def human_review(state: GuideState) -> dict:
        decision = interrupt(
            {
                "draft": state["draft"],
                "critique": state.get("critique", ""),
                "revision_count": state.get("revision_count", 0),
            }
        )
        if decision.get("decision") == "approve":
            return {"approval_status": "approved"}
        return {
            "critique": decision["feedback"],
            "revision_count": state.get("revision_count", 0) + 1,
            "approval_status": "drafting",
        }

    def route_after_review(state: GuideState) -> Literal["draft", "__end__"]:
        if state.get("approval_status") == "approved":
            return END
        return "draft"

    builder = StateGraph(GuideState)
    builder.add_node("curate", curate)
    builder.add_node("draft", draft)
    builder.add_node("evaluate", evaluate)
    builder.add_node("human_review", human_review)
    builder.add_edge(START, "curate")
    builder.add_edge("curate", "draft")
    builder.add_edge("draft", "evaluate")
    builder.add_conditional_edges("evaluate", route_after_evaluation)
    builder.add_conditional_edges("human_review", route_after_review)
    return builder.compile(checkpointer=checkpointer)


def start_workflow(graph, job_id: str, source: str, topic: str, audience: str):
    config = {"configurable": {"thread_id": job_id}}
    result = graph.invoke(
        {
            "job_id": job_id,
            "source": source,
            "topic": topic,
            "audience": audience,
            "revision_count": 0,
            "critique": "",
        },
        config,
    )
    return result, config


def resume_workflow(graph, config: dict, decision: str, feedback: str | None = None):
    return graph.invoke(Command(resume={"decision": decision, "feedback": feedback or ""}), config)
