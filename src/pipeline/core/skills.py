"""Load the skills files (rules for script writing, scenes, design) from skills/."""

from pathlib import Path

from pipeline.core.config import REPO_ROOT

SKILLS_DIR = REPO_ROOT / "skills"


def load_skills(names: list[str] | None = None, skills_dir: Path = SKILLS_DIR) -> str:
    """Concatenate skills/*.md (or only the named ones). Empty string when none exist."""
    files = sorted(skills_dir.glob("*.md"))
    files = [f for f in files if f.name.lower() != "readme.md"]
    if names:
        files = [f for f in files if f.stem in names]
    return "\n\n".join(f"## Skill: {f.stem}\n\n{f.read_text(encoding='utf-8')}" for f in files)
