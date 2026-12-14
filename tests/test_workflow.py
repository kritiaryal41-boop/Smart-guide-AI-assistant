from app.workflow import build_workflow, start_workflow


def test_evaluator_retries_an_incomplete_draft(tmp_path, monkeypatch):
    import app.workflow as workflow_module

    drafts = iter(
        [
            "# Incomplete\n\n## One\n## Two\n",
            "# Complete\n\n## One\nSource context supports this.\n## Two\nMore source context.\n## Three\nReview the source.\n",
        ]
    )
    monkeypatch.setattr(workflow_module, "draft_guide", lambda *args: next(drafts))
    graph = build_workflow(str(tmp_path / "workflow.db"))
    result, _ = start_workflow(
        graph,
        "retry-test",
        "# Topic\nThe source context supports the topic and gives useful details.",
        "Topic",
        "Beginner",
    )

    assert result["revision_count"] == 1
    assert result["approval_status"] == "reviewing"
    assert result["critique"] == ""
    assert len(result["__interrupt__"]) == 1
