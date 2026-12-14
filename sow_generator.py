import os
from typing import List
import anthropic
from pydantic import BaseModel, Field


class DeliverableItem(BaseModel):
    title: str
    description: str
    acceptance_criteria: str


class SOWDocument(BaseModel):
    project_title: str
    client_name: str
    executive_summary: str
    in_scope: List[str] = Field(default_factory=list)
    out_of_scope: List[str] = Field(default_factory=list)
    deliverables: List[DeliverableItem] = Field(default_factory=list)
    timeline_milestones: List[str] = Field(default_factory=list)
    assumptions: List[str] = Field(default_factory=list)
    risks: List[str] = Field(default_factory=list)
    unresolved_items: List[str] = Field(
        default_factory=list,
        description="Ambiguities, missing details, or open questions from the meeting that need client confirmation",
    )


def generate_sow(transcript: str, client_name: str = "Client") -> SOWDocument:
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise ValueError("ANTHROPIC_API_KEY environment variable is not set.")

    client = anthropic.Anthropic(api_key=api_key)

    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=2000,
        system=(
            "You are a senior technical consultant converting raw discovery/kickoff meeting notes "
            "into a clear, professional Statement of Work (SOW). "
            "Do NOT invent commitments or pricing that were not discussed. "
            "Put any unclear requirements, TBD dates, missing credentials/APIs, or open decisions "
            "explicitly into unresolved_items."
        ),
        messages=[
            {
                "role": "user",
                "content": f"Client Name: {client_name}\n\nMeeting Transcript / Notes:\n{transcript}",
            }
        ],
        tools=[
            {
                "name": "output_sow",
                "description": "Return the structured Statement of Work.",
                "input_schema": SOWDocument.model_json_schema(),
            }
        ],
        tool_choice={"type": "tool", "name": "output_sow"},
    )

    for block in response.content:
        if block.type == "tool_use" and block.name == "output_sow":
            return SOWDocument.model_validate(block.input)

    raise RuntimeError("Failed to generate structured SOW output.")


def render_sow_markdown(sow: SOWDocument) -> str:
    lines = [
        f"# Statement of Work: {sow.project_title}",
        f"**Client:** {sow.client_name}",
        "",
        "## 1. Executive Summary",
        sow.executive_summary,
        "",
        "## 2. Scope",
        "### In Scope",
        *[f"- {item}" for item in sow.in_scope],
        "### Out of Scope",
        *[f"- {item}" for item in sow.out_of_scope],
        "",
        "## 3. Deliverables",
    ]

    for idx, d in enumerate(sow.deliverables, start=1):
        lines.extend([
            f"### {idx}. {d.title}",
            f"- **Description:** {d.description}",
            f"- **Acceptance Criteria:** {d.acceptance_criteria}",
        ])

    lines.extend([
        "",
        "## 4. Timeline & Milestones",
        *[f"- {m}" for m in sow.timeline_milestones],
        "",
        "## 5. Assumptions",
        *[f"- {a}" for a in sow.assumptions],
        "",
        "## 6. Risks & Mitigations",
        *[f"- {r}" for r in sow.risks],
        "",
        "## 7. Unresolved Items / Open Questions",
        *[f"- {u}" for u in sow.unresolved_items],
    ])

    return "\n".join(lines)
    