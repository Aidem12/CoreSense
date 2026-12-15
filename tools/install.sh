#!/usr/bin/env bash
# Optional first installation from a trusted, locally built ZIP on Steam Deck.
set -euo pipefail
archive=$(realpath -- "${1:?Indica la ruta al ZIP generado}")
[[ "$(cat /sys/class/dmi/id/sys_vendor)" = Valve ]] || { echo "Solo Steam Deck" >&2; exit 1; }
case "$(cat /sys/class/dmi/id/board_name)" in Jupiter|Galileo) ;; *) exit 1 ;; esac
[[ $EUID -eq 0 ]] || { echo "Ejecuta con sudo en la Deck" >&2; exit 1; }
plugins=/home/deck/homebrew/plugins
[[ -d "$plugins" ]] || { echo "Instala Decky Loader primero" >&2; exit 1; }
python3 -I - "$archive" "$plugins" <<'PY'
import shutil, sys, tempfile
from pathlib import Path
from zipfile import ZipFile

archive, plugins = map(Path, sys.argv[1:])
folder = "decky-thermal-guardian"
target = plugins / folder
if target.exists() or target.is_symlink():
    sys.exit("Ya está instalado. Actualiza desde Instalar ZIP en Decky.")
with tempfile.TemporaryDirectory(dir=plugins.parent) as staging, ZipFile(archive) as z:
    for item in z.infolist():
        parts = item.filename.split("/")
        if (len(parts) < 2 or parts[0] != folder or
                any(p in ("", ".", "..") or "\\" in p for p in parts)):
            sys.exit("Estructura de ZIP inesperada")
        path = Path(staging).joinpath(*parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        with z.open(item) as src, path.open("xb") as dst:
            shutil.copyfileobj(src, dst)
        path.chmod(0o644)
    src = Path(staging) / folder
    required = ("dist/index.js", "main.py", "plugin.json", "package.json", "LICENSE",
                "systemd/agent.py", "systemd/decky-thermal-guardian.service",
                "systemd/decky-thermal-restore.service", "systemd/decky-thermal-restore.timer")
    modules = ("__init__", "hardware", "control", "session", "platform_control")
    if not all((src / p).is_file() for p in (*required, *(f"py_modules/thermal_guardian/{m}.py" for m in modules))):
        sys.exit("ZIP incompleto")
    src.rename(target)
PY
echo "Instalado. Recarga Decky o reinicia la consola para abrir el panel."
