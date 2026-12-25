"""The shape of the skill's code: what may import what, and where each kind of knowledge lives."""
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
SCRIPTS = ROOT / ".claude/skills/computer/scripts"
PACKAGE = SCRIPTS / "computer"
UNITS = ("steps", "macos")


def imports(file: Path):
    """Every module a file imports, as absolute dotted names."""
    package = file.relative_to(SCRIPTS).parent.parts if file.is_relative_to(SCRIPTS) else ()
    for node in ast.walk(ast.parse(file.read_text())):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = ".".join(package[:len(package) - node.level + 1]) if node.level else ""
            module = ".".join(part for part in (base, node.module) if part)
            if module == "computer":
                yield from (f"computer.{alias.name}" for alias in node.names)
            else:
                yield module


def unit_of(file: Path) -> str:
    return next((unit for unit in UNITS if file.is_relative_to(PACKAGE / unit)), "")


def test_scripts_holds_the_entry_point_and_one_package():
    names = {entry.name for entry in SCRIPTS.iterdir() if entry.name not in ("__pycache__", ".DS_Store")}
    assert names == {"cli.py", "computer"}
    assert not {"cli", "computer"} & sys.stdlib_module_names
    assert (PACKAGE / "__init__.py").read_text() == ""


def test_nothing_edits_the_import_path():
    for file in [*SCRIPTS.rglob("*.py"), *(ROOT / "tests").rglob("*.py")]:
        if file != Path(__file__):
            assert "sys.path" not in file.read_text(), file


def test_imports_run_one_way_and_stop_at_the_interfaces():
    allowed = {"": {"computer.steps"}, "steps": {"computer.macos"}, "macos": set()}
    for file in SCRIPTS.rglob("*.py"):
        unit = unit_of(file)
        for module in imports(file):
            if module.startswith("computer") and not (unit and module.startswith(f"computer.{unit}")):
                assert module in allowed[unit], f"{file.relative_to(ROOT)} imports {module}"


def test_tests_use_only_the_interfaces():
    for file in (ROOT / "tests").glob("*.py"):
        for module in imports(file):
            if module.startswith("computer"):
                assert module in ("computer.steps", "computer.macos"), f"{file.name} imports {module}"


def test_what_macos_calls_things_stays_in_macos():
    for file in [SCRIPTS / "cli.py", *(PACKAGE / "steps").rglob("*.py")]:
        assert not re.findall(r"\bAX\w+|\bkCG\w+|\bCGEvent\w*", file.read_text()), file
