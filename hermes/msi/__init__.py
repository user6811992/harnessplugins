"""MSI plugin: read-only installer inspection for Hermes."""

from pathlib import Path

from . import schemas, tools


def register(ctx) -> None:
    ctx.register_tool(
        name="msi_inspect",
        toolset="msi",
        schema=schemas.INSPECT,
        handler=tools.msi_inspect,
        emoji="\U0001F4E6",
    )

    skills_dir = Path(__file__).parent / "skills"
    if skills_dir.is_dir():
        for child in sorted(skills_dir.iterdir()):
            skill_md = child / "SKILL.md"
            if child.is_dir() and skill_md.exists():
                ctx.register_skill(child.name, skill_md)
