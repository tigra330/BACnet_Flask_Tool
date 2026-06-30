from pathlib import Path
from datetime import datetime
import json
import os
import re

from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory, jsonify

from bacnet_stack import (
    OBJECT_TYPES,
    PROPERTIES,
    devices_to_json,
    devices_from_json,
    scan_devices,
    read_device_info,
    read_io_points,
    read_object_list,
    read_object_list_raw,
    probe_io_points,
    read_property,
    write_property,
    generate_ede,
)

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
EXPORT_DIR = BASE_DIR / "ede_exports"
CONFIG_FILE = DATA_DIR / "config.json"
DEVICES_FILE = DATA_DIR / "devices.json"

DATA_DIR.mkdir(exist_ok=True)
EXPORT_DIR.mkdir(exist_ok=True)

DEFAULT_CONFIG = {
    "stack_dir": "~/bacnet-stack",
    "iface": "enp7s0",
    "port": 47808,
    "scan_timeout": 20,
}

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "bacnet-flask-dev-key")


def load_config():
    if CONFIG_FILE.exists():
        try:
            data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            return {**DEFAULT_CONFIG, **data}
        except Exception:
            return DEFAULT_CONFIG.copy()
    return DEFAULT_CONFIG.copy()


def save_config(config):
    CONFIG_FILE.write_text(json.dumps(config, indent=2), encoding="utf-8")


def load_devices():
    if not DEVICES_FILE.exists():
        return []
    try:
        return devices_from_json(json.loads(DEVICES_FILE.read_text(encoding="utf-8")))
    except Exception:
        return []


def save_devices(devices):
    DEVICES_FILE.write_text(json.dumps(devices_to_json(devices), indent=2), encoding="utf-8")


def get_device(device_id: int):
    for dev in load_devices():
        if dev.device_id == device_id:
            return dev
    return None


@app.context_processor
def inject_globals():
    return {
        "config": load_config(),
        "object_types": OBJECT_TYPES,
    }


@app.route("/", methods=["GET"])
def index():
    devices = load_devices()
    return render_template("index.html", devices=devices)


@app.route("/settings", methods=["POST"])
def settings():
    cfg = load_config()
    cfg["stack_dir"] = request.form.get("stack_dir", cfg["stack_dir"]).strip()
    cfg["iface"] = request.form.get("iface", cfg["iface"]).strip()
    cfg["port"] = int(request.form.get("port", cfg["port"]) or 47808)
    cfg["scan_timeout"] = int(request.form.get("scan_timeout", cfg["scan_timeout"]) or 20)
    save_config(cfg)
    flash("Einstellungen gespeichert.", "success")
    return redirect(url_for("index"))


@app.route("/scan", methods=["POST"])
def scan():
    cfg = load_config()
    try:
        devices = scan_devices(
            cfg["stack_dir"],
            cfg["iface"],
            int(cfg["port"]),
            timeout=int(cfg["scan_timeout"]),
        )

        # Optional: enrich with device info, but do not fail scan if single reads fail.
        for dev in devices:
            try:
                info = read_device_info(cfg["stack_dir"], cfg["iface"], int(cfg["port"]), dev.device_id)
                dev.object_name = info.get("object_name", "")
                dev.vendor_name = info.get("vendor_name", "")
                dev.model_name = info.get("model_name", "")
            except Exception:
                pass

        save_devices(devices)
        flash(f"Scan abgeschlossen. {len(devices)} Device(s) gefunden.", "success")
    except Exception as e:
        flash(f"Scan fehlgeschlagen: {e}", "danger")
    return redirect(url_for("devices"))


@app.route("/devices", methods=["GET"])
def devices():
    return render_template("devices.html", devices=load_devices())


@app.route("/devices/<int:device_id>", methods=["GET"])
def device_detail(device_id):
    cfg = load_config()
    dev = get_device(device_id)
    info = {}
    error = None
    try:
        info = read_device_info(cfg["stack_dir"], cfg["iface"], int(cfg["port"]), device_id)
    except Exception as e:
        error = str(e)
    return render_template("device_detail.html", device=dev, device_id=device_id, info=info, error=error)


@app.route("/devices/<int:device_id>/ede", methods=["POST"])
def create_ede(device_id):
    cfg = load_config()
    yabe_nul = bool(request.form.get("yabe_nul"))
    suffix = "yabe" if yabe_nul else "csv"
    filename = f"Device_{device_id}_EDE_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{suffix}.csv"
    path = EXPORT_DIR / filename

    try:
        generate_ede(
            cfg["stack_dir"],
            cfg["iface"],
            int(cfg["port"]),
            device_id,
            path,
            yabe_nul=yabe_nul,
        )
        flash(f"EDE-Datei erzeugt: {filename}", "success")
        return redirect(url_for("download_file", filename=filename))
    except Exception as e:
        flash(f"EDE-Erzeugung fehlgeschlagen: {e}", "danger")
        return redirect(url_for("device_detail", device_id=device_id))


@app.route("/downloads/<path:filename>", methods=["GET"])
def download_file(filename):
    # Prevent path traversal.
    safe = Path(filename).name
    return send_from_directory(EXPORT_DIR, safe, as_attachment=True)


@app.route("/devices/<int:device_id>/io", methods=["GET"])
def io_menu(device_id):
    cfg = load_config()
    dev = get_device(device_id)
    points = []
    error = None
    try:
        points = read_io_points(cfg["stack_dir"], cfg["iface"], int(cfg["port"]), device_id)
    except Exception as e:
        error = str(e)
    return render_template("io.html", device=dev, device_id=device_id, points=points, error=error)


@app.route("/devices/<int:device_id>/objectlist", methods=["GET"])
def objectlist_debug(device_id):
    cfg = load_config()
    raw = ""
    parsed = []
    probed = []
    error = None
    try:
        raw = read_object_list_raw(cfg["stack_dir"], cfg["iface"], int(cfg["port"]), device_id)
        parsed = read_object_list(cfg["stack_dir"], cfg["iface"], int(cfg["port"]), device_id)
        probed = probe_io_points(cfg["stack_dir"], cfg["iface"], int(cfg["port"]), device_id, max_instance=32)
    except Exception as e:
        error = str(e)
    return render_template(
        "objectlist.html",
        device_id=device_id,
        raw=raw,
        parsed=parsed,
        probed=probed,
        error=error,
    )


@app.route("/devices/<int:device_id>/io/values", methods=["POST"])
def io_values(device_id):
    """AJAX-Endpunkt für automatische IO-Wertaktualisierung.

    Erwartet JSON:
      {"points": [{"object_type": 0, "instance": 0}, ...]}

    Gibt JSON mit current presentValue zurück.
    """
    cfg = load_config()
    payload = request.get_json(silent=True) or {}
    points = payload.get("points", [])
    results = []

    for point in points:
        try:
            obj_type = int(point.get("object_type"))
            instance = int(point.get("instance"))

            value = read_property(
                cfg["stack_dir"],
                cfg["iface"],
                int(cfg["port"]),
                device_id,
                obj_type,
                instance,
                PROPERTIES["presentValue"],
                timeout=6,
            )

            results.append({
                "object_type": obj_type,
                "instance": instance,
                "present_value": value,
                "ok": True,
                "error": "",
            })
        except Exception as e:
            results.append({
                "object_type": point.get("object_type"),
                "instance": point.get("instance"),
                "present_value": "",
                "ok": False,
                "error": str(e),
            })

    return jsonify({"ok": True, "points": results})


@app.route("/devices/<int:device_id>/write_ajax", methods=["POST"])
def write_io_ajax(device_id):
    """AJAX-Schreiben ohne Seitenreload, damit die IO-Liste nicht springt."""
    cfg = load_config()
    try:
        obj_type = int(request.form["object_type"])
        instance = int(request.form["instance"])
        priority = int(request.form.get("priority", 16) or 16)
        raw_value = request.form.get("value", "").strip()
        relinquish = bool(request.form.get("relinquish"))

        if priority < 1 or priority > 16:
            raise ValueError("Priorität muss zwischen 1 und 16 liegen.")

        if obj_type not in (1, 2, 4, 5):
            raise ValueError("Schreiben ist nur für AO, AV, BO und BV erlaubt.")

        if relinquish:
            tag = 0
            value = "0"
        elif obj_type in (4, 5):
            if raw_value.lower() in ("active", "ein", "on", "true", "1"):
                value = "1"
            elif raw_value.lower() in ("inactive", "aus", "off", "false", "0"):
                value = "0"
            else:
                raise ValueError("Binary-Wert muss 0/1, active/inactive oder ein/aus sein.")
            tag = 9
        else:
            float(raw_value.replace(",", "."))
            value = raw_value.replace(",", ".")
            tag = 4

        result = write_property(
            cfg["stack_dir"],
            cfg["iface"],
            int(cfg["port"]),
            device_id,
            obj_type,
            instance,
            PROPERTIES["presentValue"],
            priority,
            tag,
            value,
        )

        # Direkt danach Wert neu lesen, damit die Zeile aktualisiert wird.
        new_value = ""
        try:
            new_value = read_property(
                cfg["stack_dir"],
                cfg["iface"],
                int(cfg["port"]),
                device_id,
                obj_type,
                instance,
                PROPERTIES["presentValue"],
                timeout=6,
            )
        except Exception:
            pass

        return jsonify({
            "ok": True,
            "message": f"Schreiben erfolgreich: {result or 'OK'}",
            "present_value": new_value,
            "object_type": obj_type,
            "instance": instance,
        })
    except Exception as e:
        return jsonify({"ok": False, "message": f"Schreiben fehlgeschlagen: {e}"}), 400


@app.route("/devices/<int:device_id>/write", methods=["POST"])
def write_io(device_id):
    cfg = load_config()
    try:
        obj_type = int(request.form["object_type"])
        instance = int(request.form["instance"])
        priority = int(request.form.get("priority", 16) or 16)
        raw_value = request.form.get("value", "").strip()
        relinquish = bool(request.form.get("relinquish"))

        if priority < 1 or priority > 16:
            raise ValueError("Priorität muss zwischen 1 und 16 liegen.")

        if obj_type not in (1, 2, 4, 5):
            raise ValueError("Schreiben ist nur für AO, AV, BO und BV erlaubt.")

        if relinquish:
            tag = 0
            value = "0"
        elif obj_type in (4, 5):
            # binaryOutput/binaryValue presentValue is enumerated: 0 inactive, 1 active.
            if raw_value.lower() in ("active", "ein", "on", "true", "1"):
                value = "1"
            elif raw_value.lower() in ("inactive", "aus", "off", "false", "0"):
                value = "0"
            else:
                raise ValueError("Binary-Wert muss 0/1, active/inactive oder ein/aus sein.")
            tag = 9
        else:
            # analogOutput/analogValue presentValue as real.
            float(raw_value.replace(",", "."))
            value = raw_value.replace(",", ".")
            tag = 4

        result = write_property(
            cfg["stack_dir"],
            cfg["iface"],
            int(cfg["port"]),
            device_id,
            obj_type,
            instance,
            PROPERTIES["presentValue"],
            priority,
            tag,
            value,
        )
        flash(f"Schreiben erfolgreich: {result or 'OK'}", "success")
    except Exception as e:
        flash(f"Schreiben fehlgeschlagen: {e}", "danger")

    return redirect(url_for("io_menu", device_id=device_id))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
