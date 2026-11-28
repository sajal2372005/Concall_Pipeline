from summarize.schema import ConcallSummary


def render_markdown(s: ConcallSummary) -> str:
    lines = [
        f"# {s.company} ({s.nse_symbol}) — {s.quarter} Concall Summary",
        f"**Call Date:** {s.call_date} | **Source:** [{s.source}]({s.source_url}) | **Tone:** {s.management_tone}",
        "",
        "## TL;DR",
        *[f"- {item}" for item in s.tldr],
        "",
        "## Management Commentary",
        *[f"- {item}" for item in s.management_commentary],
        "",
        "## Guidance & Outlook",
        *([f"- {item}" for item in s.guidance] or ["- *No explicit forward guidance stated.*"]),
        "",
        "## Segment / Vertical Performance",
        *([f"- **{seg.segment}:** {seg.notes}" for seg in s.segment_performance] or ["- *Not broken out on call.*"]),
        "",
        "## Key Metrics Called Out",
    ]

    if s.key_metrics:
        lines.append("| Metric | Value | Context |")
        lines.append("| :--- | :--- | :--- |")
        for m in s.key_metrics:
            lines.append(f"| {m.metric} | {m.value} | {m.context} |")
    else:
        lines.append("- *No specific headline metrics extracted.*")

    lines.extend(["", "## Notable Q&A"])
    if s.notable_qa:
        for qa in s.notable_qa:
            lines.append(f"- **Q ({qa.asked_by}):** {qa.question}")
            lines.append(f"  - **A:** {qa.answer}")
    else:
        lines.append("- *No Q&A section present.*")

    lines.extend([
        "",
        "## Risks & Concerns",
        *([f"- {r}" for r in s.risks] or ["- *None explicitly flagged.*"]),
        "",
    ])
    return "\n".join(lines)