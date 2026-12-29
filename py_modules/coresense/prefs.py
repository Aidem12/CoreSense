"""Panel preferences, stored apart from the thermal settings sent to the fan agent."""
import copy
import json

from .control import atomic_json

POSITIONS = ("top-left", "top-center", "top-right", "bottom-left", "bottom-center", "bottom-right")
# Order is the order shown on screen. Value: enabled by default.
ITEMS = {
    "fps": True, "fps_low_1": True, "fps_low_01": False, "fps_graph": True,
    "cpu_load": True, "cpu_temp": True, "cpu_power": True, "cpu_clock": False,
    "gpu_load": True, "gpu_temp": True, "gpu_power": True, "gpu_clock": False,
    "ram": True, "vram": True,
    "battery": True, "battery_time": True, "battery_power": False,
    "tdp": True, "fan": False, "throttling": False,
}
DEFAULTS = {
    "auto_start": False,
    "record": True,
    "overlay": {"enabled": False, "position": "top-left", "font_size": 24, "items": dict(ITEMS)},
}


def validate(data):
    if not isinstance(data, dict):
        raise ValueError("Preferencias inválidas")
    result = copy.deepcopy(DEFAULTS)
    if "auto_start" in data:
        if type(data["auto_start"]) is not bool:
            raise ValueError("Valor de inicio automático inválido")
        result["auto_start"] = data["auto_start"]
    if "record" in data:
        if type(data["record"]) is not bool:
            raise ValueError("Valor de datos de partidas inválido")
        result["record"] = data["record"]
    overlay = data.get("overlay", {})
    if not isinstance(overlay, dict):
        raise ValueError("Overlay inválido")
    target = result["overlay"]
    if "enabled" in overlay:
        if type(overlay["enabled"]) is not bool:
            raise ValueError("Valor del overlay inválido")
        target["enabled"] = overlay["enabled"]
    if "position" in overlay:
        if overlay["position"] not in POSITIONS:
            raise ValueError("Posición del overlay inválida")
        target["position"] = overlay["position"]
    if "font_size" in overlay:
        size = overlay["font_size"]
        if type(size) is not int or not 14 <= size <= 40:
            raise ValueError("Tamaño de letra fuera de rango")
        target["font_size"] = size
    items = overlay.get("items", {})
    if not isinstance(items, dict):
        raise ValueError("Métricas inválidas")
    for key, value in items.items():
        if key not in ITEMS or type(value) is not bool:
            raise ValueError(f"Métrica desconocida: {key}")
        target["items"][key] = value
    return result


def load(path):
    try:
        return validate(json.loads(path.read_text(encoding="utf8")))
    except (OSError, ValueError):
        return copy.deepcopy(DEFAULTS)


def save(path, data):
    data = validate(data)
    atomic_json(path, data)
    return data
