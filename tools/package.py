"""Package an already built Decky frontend. Called after a successful Rollup build."""
import json
import os
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
FOLDER = "CoreSense"
FILES = [
    "package.json", "plugin.json", "main.py", "dist/index.js", "README.md", "LICENSE",
    "systemd/agent.py", "systemd/coresense-fan.service",
    "systemd/coresense-restore.service", "systemd/coresense-restore.timer",
    *["py_modules/coresense/" + name + ".py" for name in
      ("__init__", "hardware", "control", "session", "platform_control", "prefs", "overlay", "games", "record")],
]


def package(root=ROOT):
    root = Path(root)
    bundle = root / "dist/index.js"
    for name in FILES:
        if not (root / name).is_file() or not (root / name).stat().st_size:
            raise ValueError(f"Falta {name}. Ejecuta build-and-package.")
    sources = [*root.joinpath("src").rglob("*.tsx"), *root.joinpath("src").rglob("*.ts"),
               *(root / f for f in ("rollup.config.js", "package.json", "plugin.json", "pnpm-lock.yaml"))]
    if any(p.stat().st_mtime_ns > bundle.stat().st_mtime_ns for p in sources):
        raise ValueError("El frontend compilado es anterior al código. Repite la compilación.")
    version = json.loads((root / "package.json").read_text())["version"]
    output = root / "out"
    output.mkdir(exist_ok=True)
    target = output / f"{FOLDER}-v{version}.zip"
    with tempfile.NamedTemporaryFile(dir=output, delete=False) as f:
        temporary = Path(f.name)
    try:
        with ZipFile(temporary, "w", compression=ZIP_DEFLATED) as z:
            for name in FILES:
                z.write(root / name, f"{FOLDER}/{name}")
        with ZipFile(temporary) as z:
            if z.testzip() or set(z.namelist()) != {f"{FOLDER}/{p}" for p in FILES}:
                raise ValueError("ZIP incompleto")
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    return target


if __name__ == "__main__":
    print(package())
