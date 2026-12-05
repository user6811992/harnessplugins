"""Heretic plugin: headless decensoring jobs from Hermes Desktop or CLI."""

from pathlib import Path

from . import schemas, tools


def register(ctx) -> None:
    ctx.register_tool(
        name="heretic_start",
        toolset="heretic",
        schema=schemas.START,
        handler=tools.start,
        emoji="\U0001F9EA",
    )
    ctx.register_tool(
        name="heretic_status",
        toolset="heretic",
        schema=schemas.STATUS,
        handler=tools.status,
        emoji="\U0001F50E",
    )
    ctx.register_tool(
        name="heretic_cancel",
        toolset="heretic",
        schema=schemas.CANCEL,
        handler=tools.cancel,
        emoji="\U0001F6D1",
    )

    skills_dir = Path(__file__).parent / "skills"
    if skills_dir.is_dir():
        for child in sorted(skills_dir.iterdir()):
            skill_md = child / "SKILL.md"
            if child.is_dir() and skill_md.exists():
                ctx.register_skill(child.name, skill_md)
