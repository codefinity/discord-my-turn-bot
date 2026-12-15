"""The hexagonal design's import rules (docs/Architecture.md), checked on the source."""

import ast
from pathlib import Path

import pytest

BOT = Path(__file__).parent.parent / "bot"


def imports_of(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def modules_in(folder: str) -> list[Path]:
    return sorted((BOT / folder).rglob("*.py"))


@pytest.mark.parametrize("path", modules_in("core"), ids=lambda path: str(path.relative_to(BOT)))
def test_the_core_imports_neither_discord_nor_a_database_nor_an_adapter(path):
    forbidden = ("discord", "sqlite3", "aiosqlite", "bot.adapters")
    for name in imports_of(path):
        assert not name.startswith(forbidden), f"{path.name} imports {name}"


@pytest.mark.parametrize(
    "path", modules_in("adapters/driving"), ids=lambda path: str(path.relative_to(BOT))
)
def test_driving_adapters_call_the_core_only_through_its_ports(path):
    for name in imports_of(path):
        assert not name.startswith("bot.core.use_cases"), f"{path.name} imports {name}"
        assert not name.startswith("bot.adapters.driven"), f"{path.name} imports {name}"
