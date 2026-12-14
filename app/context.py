import re


def curate_context(source: str, topic: str, max_chars: int = 12000) -> str:
    """Keep topic-relevant heading sections and avoid passing a whole large document."""
    sections: list[tuple[str, str]] = []
    heading = "Notes"
    paragraphs: list[str] = []
    for line in source.splitlines():
        if line.startswith("#"):
            if paragraphs:
                sections.append((heading, "\n".join(paragraphs).strip()))
            heading, paragraphs = line, [line]
        elif line.strip():
            paragraphs.append(line)
    if paragraphs:
        sections.append((heading, "\n".join(paragraphs).strip()))
    if not sections:
        sections = [("Notes", source.strip())]

    terms = {term.lower() for term in re.findall(r"[\w+#.-]+", topic) if len(term) > 1}
    scored = []
    for index, (title, text) in enumerate(sections):
        haystack = f"{title}\n{text}".lower()
        score = sum(haystack.count(term) for term in terms)
        if score:
            scored.append((score, index, text))
    selected = [item[2] for item in sorted(scored, key=lambda item: (-item[0], item[1]))]
    if not selected:
        selected = [text for _, text in sections[:2]]

    result: list[str] = []
    used = 0
    for section in selected:
        remaining = max_chars - used
        if remaining <= 0:
            break
        excerpt = section[:remaining]
        result.append(excerpt)
        used += len(excerpt)
    return "\n\n".join(result)
