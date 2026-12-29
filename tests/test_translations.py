"""Every message the backend can show has an English version in the panel (src/i18n.ts)."""
import ast
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = [ROOT / "main.py", ROOT / "systemd" / "agent.py", *sorted((ROOT / "py_modules" / "coresense").glob("*.py"))]
CONSTANTS = {"STEAM_TOOK_OVER", "CHECKING", "NO_DECK", "NO_ROOT", "NO_VERSION"}


def texts(node):
    """String constants under a node, except those used as keys, arguments of calls or format specs."""
    if isinstance(node, ast.Constant):
        return [node.value] if isinstance(node.value, str) else []
    if isinstance(node, ast.JoinedStr):
        return [part.value for part in node.values if isinstance(part, ast.Constant)]
    if isinstance(node, ast.BoolOp):
        return [text for value in node.values for text in texts(value)]
    return []


def messages(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
            for arg in node.exc.args:
                yield from texts(arg)
        elif isinstance(node, ast.Assign):
            target = node.targets[0]
            if getattr(target, "id", "") in CONSTANTS or getattr(target, "attr", "") in ("error", "reason", "last_stop"):
                yield from texts(node.value)
        elif isinstance(node, ast.FunctionDef) and node.name == "available":
            for inner in ast.walk(node):
                if isinstance(inner, ast.Return):
                    yield from texts(inner.value)


class TranslationTests(unittest.TestCase):
    def test_every_backend_message_is_translated(self):
        source = (ROOT / "src" / "i18n.ts").read_text(encoding="utf8")
        found = {text for file in FILES for text in messages(ast.parse(file.read_text(encoding="utf8")))
                 if sum(char.isalpha() for char in text) > 3}
        self.assertGreater(len(found), 60)
        missing = sorted(text for text in found if json.dumps(text, ensure_ascii=False) + ":" not in source)
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
