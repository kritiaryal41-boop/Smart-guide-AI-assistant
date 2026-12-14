def _crew_draft(topic: str, audience: str, context: str, critique: str | None) -> str:
    try:
        from crewai import Agent, Crew, LLM, Process, Task
    except ImportError as exc:
        raise RuntimeError("CrewAI is not installed. Install the optional 'ai' dependencies.") from exc

    from app.config import settings

    model = LLM(model=settings.gemini_model, api_key=settings.gemini_api_key)
    outliner = Agent(
        role="Technical Outliner",
        goal="Create a logical three-to-four-section learning outline grounded in supplied notes.",
        backstory="You organize technical material for learners without adding outside facts.",
        llm=model,
        verbose=False,
    )
    writer = Agent(
        role="Technical Writer",
        goal="Write an accurate study guide using only the supplied source context.",
        backstory="You clearly distinguish source-supported facts from missing information.",
        llm=model,
        verbose=False,
    )
    syntax = Agent(
        role="Code and Syntax Specialist",
        goal="Validate code examples and markdown formatting; remove unsupported or invalid examples.",
        backstory="You preserve the meaning of source material and flag incomplete technical details.",
        llm=model,
        verbose=False,
    )
    editor = Agent(
        role="Editorial and Style Reviewer",
        goal=f"Polish the guide for {audience} while preserving source fidelity.",
        backstory="You make technical writing clear, consistent, and easy to study.",
        llm=model,
        verbose=False,
    )
    scope = f"Topic: {topic}\nAudience: {audience}\nSource context:\n{context}"
    if critique:
        scope += f"\nRequired revision feedback:\n{critique}"
    outline_task = Task(
        description=f"{scope}\nCreate only a three-to-four-section outline. Do not add facts.",
        expected_output="A concise Markdown outline with three or four sections.",
        agent=outliner,
    )
    writer_task = Task(
        description=f"{scope}\nUse the outline and write the study guide. Ground every claim in the source.",
        expected_output="A complete Markdown study guide with key takeaways and review questions.",
        agent=writer,
        context=[outline_task],
    )
    syntax_task = Task(
        description="Check the draft's code, syntax, and markdown. Preserve only source-supported examples.",
        expected_output="A technically checked Markdown guide.",
        agent=syntax,
        context=[writer_task],
    )
    edit_task = Task(
        description=f"Edit the checked draft for the target audience ({audience}); do not introduce new facts.",
        expected_output="The polished final Markdown study guide.",
        agent=editor,
        context=[syntax_task],
    )
    result = Crew(
        agents=[outliner, writer, syntax, editor],
        tasks=[outline_task, writer_task, syntax_task, edit_task],
        process=Process.sequential,
        verbose=False,
    ).kickoff()
    return str(result)


def draft_guide(
    topic: str,
    audience: str,
    context: str,
    outline: str,
    critique: str | None,
) -> str:
    from app.config import settings

    if settings.gemini_api_key:
        return _crew_draft(topic, audience, context, critique)

    source_lines = [line.strip() for line in context.splitlines() if line.strip()]
    source_excerpt = "\n".join(f"> {line}" for line in source_lines[:8])
    feedback = f"\n\n### Revision focus\n{critique}" if critique else ""
    sections = [line[2:].strip() for line in outline.splitlines() if line.startswith("- ")]
    body = "\n".join(
        f"## {section}\n"
        + (source_excerpt if index == 0 else f"Review the source notes under this section and connect them to **{topic}**.")
        for index, section in enumerate(sections)
    )
    return (
        f"# {topic}: Study Guide\n\n"
        f"**For:** {audience}\n\n"
        f"{body}\n\n"
        "## Key takeaways\n"
        f"- The material in this guide is limited to the supplied notes about {topic}.\n\n"
        "## Review questions\n"
        f"- Which details in the source notes explain {topic}?\n"
        "- What information would you want clarified before applying these notes?\n\n"
        f"## Source context\n{source_excerpt}{feedback}\n"
    )
