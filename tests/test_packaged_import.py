import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]


class PackagedImportTests(unittest.TestCase):
    def test_decky_entrypoint_loads_bundled_modules_from_an_unrelated_cwd(self):
        packager = runpy.run_path(str(ROOT / "tools/package.py"))
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp) / "source"
            install = Path(tmp) / "plugins"
            cwd = Path(tmp) / "unrelated"
            cwd.mkdir()
            for name in [*packager["FILES"], "rollup.config.js", "pnpm-lock.yaml"]:
                if name != "dist/index.js":
                    dest = stage / name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(ROOT / name, dest)
            # Only the Python entry point is under test. Supply the bundle
            # input last so this fixture also works on a clean checkout.
            (stage / "dist").mkdir()
            (stage / "dist/index.js").write_text("export default {};\n", encoding="utf8")
            with ZipFile(packager["package"](stage)) as archive:
                archive.extractall(install)

            probe = """
import importlib.util
from pathlib import Path
import sys
from types import ModuleType

root = Path(sys.argv[1])
sys.modules["decky"] = ModuleType("decky")
spec = importlib.util.spec_from_file_location("decky_plugin_entry", root / "main.py")
entry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(entry)
assert callable(entry.Plugin._main)
import coresense.prefs, coresense.overlay, coresense.games, coresense.record
package = root / "py_modules" / "coresense"
for name in ("__init__", "control", "hardware", "platform_control", "session", "prefs", "overlay", "games", "record"):
    key = "coresense" if name == "__init__" else "coresense." + name
    assert Path(sys.modules[key].__file__).resolve() == package / (name + ".py"), key
"""
            result = subprocess.run(
                [sys.executable, "-ISB", "-c", probe, str(install / packager["FOLDER"])],
                cwd=cwd, capture_output=True, text=True, timeout=20,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
