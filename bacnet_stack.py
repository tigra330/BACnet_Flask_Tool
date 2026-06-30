import os
import re
import csv
import json
import subprocess
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


OBJECT_TYPES = {
    0: "analogInput",
    1: "analogOutput",
    2: "analogValue",
    3: "binaryInput",
    4: "binaryOutput",
    5: "binaryValue",
    6: "calendar",
    8: "device",
    10: "file",
    13: "multiStateInput",
    14: "multiStateOutput",
    19: "multiStateValue",
    17: "schedule",
}

# bacnet-stack gibt Objekttypen je nach Version gerne mit Bindestrich aus,
# z. B. "analog-input" statt "analogInput".
OBJECT_TYPE_ALIASES = {
    "analoginput": 0,
    "analog-input": 0,
    "analog_input": 0,
    "analog output": 1,
    "analogoutput": 1,
    "analog-output": 1,
    "analog_output": 1,
    "analogvalue": 2,
    "analog-value": 2,
    "analog_value": 2,
    "binaryinput": 3,
    "binary-input": 3,
    "binary_input": 3,
    "binaryoutput": 4,
    "binary-output": 4,
    "binary_output": 4,
    "binaryvalue": 5,
    "binary-value": 5,
    "binary_value": 5,
    "calendar": 6,
    "device": 8,
    "file": 10,
    "multistateinput": 13,
    "multi-state-input": 13,
    "multi_state_input": 13,
    "multistateoutput": 14,
    "multi-state-output": 14,
    "multi_state_output": 14,
    "schedule": 17,
    "multistatevalue": 19,
    "multi-state-value": 19,
    "multi_state_value": 19,
}

OBJECT_TYPE_NAMES_TO_ID = {v: k for k, v in OBJECT_TYPES.items()}
OBJECT_TYPE_NAMES_TO_ID.update(OBJECT_TYPE_ALIASES)

PROPERTIES = {
    "objectName": 77,
    "description": 28,
    "presentValue": 85,
    "objectList": 76,
    "modelName": 70,
    "vendorName": 121,
    "units": 117,
    "minPresentValue": 69,
    "maxPresentValue": 65,
    "outOfService": 81,
    "priorityArray": 87,
    "relinquishDefault": 104,
}


@dataclass
class BacnetDevice:
    device_id: int
    mac_hex: str
    ip: str
    port: int
    snet: str = "0"
    sadr: str = "00"
    apdu: str = ""
    object_name: str = ""
    vendor_name: str = ""
    model_name: str = ""


def _expand(path: str) -> str:
    return str(Path(path).expanduser())


def command_path(stack_dir: str, command: str) -> str:
    exe = Path(_expand(stack_dir)) / "bin" / command
    return str(exe)


def run_stack_command(
    stack_dir: str,
    iface: str,
    port: int,
    args: List[str],
    timeout: int = 20,
) -> Tuple[int, str, str]:
    env = os.environ.copy()
    env["BACNET_IFACE"] = iface
    env["BACNET_IP_PORT"] = str(port)

    proc = subprocess.run(
        args,
        cwd=_expand(stack_dir),
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    return proc.returncode, proc.stdout, proc.stderr


def hex_mac_to_ip_port(mac_hex: str) -> Tuple[str, int]:
    parts = mac_hex.split(":")
    if len(parts) >= 6:
        ip = ".".join(str(int(x, 16)) for x in parts[:4])
        port = int(parts[4] + parts[5], 16)
        return ip, port
    return "", 0


def parse_bacwi(output: str) -> List[BacnetDevice]:
    devices: List[BacnetDevice] = []
    for line in output.splitlines():
        line = line.strip()
        if not line or line.startswith(";"):
            continue
        # Example:
        # 2246371 C0:A8:02:CE:BA:C0    0     00                   480
        m = re.match(r"^(\d+)\s+([0-9A-Fa-f:]+)\s+(\S+)\s+(\S+)\s*(\S*)", line)
        if not m:
            continue
        device_id = int(m.group(1))
        mac_hex = m.group(2).upper()
        ip, mac_port = hex_mac_to_ip_port(mac_hex)
        devices.append(
            BacnetDevice(
                device_id=device_id,
                mac_hex=mac_hex,
                ip=ip,
                port=mac_port,
                snet=m.group(3),
                sadr=m.group(4),
                apdu=m.group(5) or "",
            )
        )
    return devices


def scan_devices(stack_dir: str, iface: str, port: int, timeout: int = 20) -> List[BacnetDevice]:
    cmd = [command_path(stack_dir, "bacwi"), "-1"]
    rc, out, err = run_stack_command(stack_dir, iface, port, cmd, timeout=timeout)
    if rc != 0 and not out:
        raise RuntimeError(f"bacwi Fehler:\n{err.strip()}")
    return parse_bacwi(out)


def clean_value(value: str) -> str:
    value = value.strip()
    if value.startswith("Error:"):
        return ""
    if value.startswith("BACnet Error:"):
        return ""
    if value.startswith('"') and value.endswith('"'):
        return value[1:-1]
    return value


def read_property(
    stack_dir: str,
    iface: str,
    port: int,
    device_id: int,
    object_type: int,
    instance: int,
    property_id: int,
    timeout: int = 15,
) -> str:
    cmd = [
        command_path(stack_dir, "bacrp"),
        str(device_id),
        str(object_type),
        str(instance),
        str(property_id),
    ]
    rc, out, err = run_stack_command(stack_dir, iface, port, cmd, timeout=timeout)
    if rc != 0 and not out:
        raise RuntimeError(err.strip() or f"bacrp Fehler rc={rc}")
    return clean_value(out.strip())


def try_read_property(*args: Any, **kwargs: Any) -> str:
    try:
        return read_property(*args, **kwargs)
    except Exception:
        return ""


def write_property(
    stack_dir: str,
    iface: str,
    port: int,
    device_id: int,
    object_type: int,
    instance: int,
    property_id: int,
    priority: int,
    tag: int,
    value: str,
    timeout: int = 15,
) -> str:
    cmd = [
        command_path(stack_dir, "bacwp"),
        str(device_id),
        str(object_type),
        str(instance),
        str(property_id),
        str(priority),
        "-1",
        str(tag),
        str(value),
    ]
    rc, out, err = run_stack_command(stack_dir, iface, port, cmd, timeout=timeout)
    if rc != 0:
        raise RuntimeError((err or out or f"bacwp Fehler rc={rc}").strip())
    return (out or err or "OK").strip()


def normalize_object_type_name(name: str) -> str:
    """Normalisiert BACnet-Objekttyp-Namen aus bacnet-stack-Ausgaben."""
    name = name.strip().strip("()[]{}:,;").lower()
    # Sonderfall: "analog input" mit Leerzeichen
    name = re.sub(r"\s+", "-", name)
    return name


def object_type_id_from_name(name: str) -> Optional[int]:
    normalized = normalize_object_type_name(name)
    compact = normalized.replace("-", "").replace("_", "")
    return (
        OBJECT_TYPE_ALIASES.get(normalized)
        or OBJECT_TYPE_ALIASES.get(compact)
        or OBJECT_TYPE_NAMES_TO_ID.get(normalized)
        or OBJECT_TYPE_NAMES_TO_ID.get(compact)
    )


def parse_object_identifier(text: str) -> List[Tuple[int, int]]:
    """Extrahiert BACnet Object Identifier aus verschiedenen bacnet-stack-Ausgabeformaten.

    Unterstützte Beispiele:
      - (analog-input, 0)
      - analog-input, 0
      - analogInput 0
      - object-identifier: (binary-output, 7)
      - objectIdentifier: analog-value 12
      - (4, 0)
    """
    objects: List[Tuple[int, int]] = []
    seen = set()

    aliases = sorted(OBJECT_TYPE_ALIASES.keys(), key=len, reverse=True)
    alias_pattern = "|".join(re.escape(a) for a in aliases)

    patterns = [
        # (analog-input, 0), analog-input, 0, analog-input 0
        rf"\(?\b({alias_pattern})\b\)?\s*[, ]\s*(\d+)\b",
        # object type = analog-input, instance = 0
        rf"(?:type|object-type|object type)\s*[:=]\s*({alias_pattern}).*?(?:instance|object-instance|object instance)\s*[:=]\s*(\d+)",
        # numeric pair: (4, 0)
        r"\((\d+)\s*,\s*(\d+)\)",
    ]

    for pattern in patterns:
        for match in re.finditer(pattern, text, flags=re.IGNORECASE | re.DOTALL):
            first = match.group(1)
            inst = int(match.group(2))

            if first.isdigit():
                obj_type = int(first)
            else:
                obj_type = object_type_id_from_name(first)
                if obj_type is None:
                    continue

            key = (obj_type, inst)
            if key not in seen:
                seen.add(key)
                objects.append(key)

    return objects


def read_object_list_raw(
    stack_dir: str,
    iface: str,
    port: int,
    device_id: int,
) -> str:
    return read_property(
        stack_dir,
        iface,
        port,
        device_id,
        8,
        device_id,
        PROPERTIES["objectList"],
        timeout=30,
    )

def read_object_list(
    stack_dir: str,
    iface: str,
    port: int,
    device_id: int,
) -> List[Tuple[int, int]]:
    raw = read_property(
        stack_dir,
        iface,
        port,
        device_id,
        8,
        device_id,
        PROPERTIES["objectList"],
        timeout=30,
    )
    objects = parse_object_identifier(raw)
    if objects:
        return objects

    # Array-index fallback: property objectList can be array-like in some devices.
    # Index 0 may contain number of entries.
    objects = []
    for index in range(1, 1000):
        cmd = [
            command_path(stack_dir, "bacrp"),
            str(device_id),
            "8",
            str(device_id),
            str(PROPERTIES["objectList"]),
            str(index),
        ]
        try:
            rc, out, err = run_stack_command(stack_dir, iface, port, cmd, timeout=8)
        except Exception:
            break
        if rc != 0 or not out.strip():
            break
        parsed = parse_object_identifier(out)
        if parsed:
            objects.extend(parsed)
        else:
            break

    # remove duplicates
    result = []
    seen = set()
    for obj in objects:
        if obj not in seen:
            seen.add(obj)
            result.append(obj)
    return result


def read_device_info(stack_dir: str, iface: str, port: int, device_id: int) -> Dict[str, str]:
    return {
        "object_name": try_read_property(stack_dir, iface, port, device_id, 8, device_id, PROPERTIES["objectName"]),
        "vendor_name": try_read_property(stack_dir, iface, port, device_id, 8, device_id, PROPERTIES["vendorName"]),
        "model_name": try_read_property(stack_dir, iface, port, device_id, 8, device_id, PROPERTIES["modelName"]),
    }


def read_object_info(
    stack_dir: str,
    iface: str,
    port: int,
    device_id: int,
    obj_type: int,
    instance: int,
    include_present_value: bool = True,
) -> Dict[str, Any]:
    info = {
        "object_type": obj_type,
        "object_type_name": OBJECT_TYPES.get(obj_type, str(obj_type)),
        "instance": instance,
        "object_name": try_read_property(stack_dir, iface, port, device_id, obj_type, instance, PROPERTIES["objectName"]),
        "description": try_read_property(stack_dir, iface, port, device_id, obj_type, instance, PROPERTIES["description"]),
        "present_value": "",
        "units": "",
        "min_present_value": "",
        "max_present_value": "",
        "out_of_service": "",
        "relinquish_default": "",
    }

    if include_present_value and obj_type != 8:
        info["present_value"] = try_read_property(stack_dir, iface, port, device_id, obj_type, instance, PROPERTIES["presentValue"])
        info["out_of_service"] = try_read_property(stack_dir, iface, port, device_id, obj_type, instance, PROPERTIES["outOfService"])

    if obj_type in (0, 1, 2):
        info["units"] = try_read_property(stack_dir, iface, port, device_id, obj_type, instance, PROPERTIES["units"])
        info["min_present_value"] = try_read_property(stack_dir, iface, port, device_id, obj_type, instance, PROPERTIES["minPresentValue"])
        info["max_present_value"] = try_read_property(stack_dir, iface, port, device_id, obj_type, instance, PROPERTIES["maxPresentValue"])

    if obj_type in (1, 2, 4, 5):
        info["relinquish_default"] = try_read_property(stack_dir, iface, port, device_id, obj_type, instance, PROPERTIES["relinquishDefault"])

    return info


def probe_io_points(
    stack_dir: str,
    iface: str,
    port: int,
    device_id: int,
    max_instance: int = 32,
) -> List[Tuple[int, int]]:
    """Fallback, falls objectList nicht gelesen/geparst werden kann.

    Es werden typische IO-Objekttypen mit Instanzen 0..max_instance-1
    durch Lesen von objectName getestet. Nicht vorhandene Objekte liefern
    normalerweise schnell einen Fehler und werden ignoriert.
    """
    found: List[Tuple[int, int]] = []
    for obj_type in (0, 1, 2, 3, 4, 5):
        for instance in range(max_instance):
            name = try_read_property(
                stack_dir,
                iface,
                port,
                device_id,
                obj_type,
                instance,
                PROPERTIES["objectName"],
                timeout=4,
            )
            if name:
                found.append((obj_type, instance))
    return found



def read_io_points(stack_dir: str, iface: str, port: int, device_id: int) -> List[Dict[str, Any]]:
    objects = read_object_list(stack_dir, iface, port, device_id)
    io_types = {0, 1, 2, 3, 4, 5}
    io_objects = [(obj_type, instance) for obj_type, instance in objects if obj_type in io_types]

    # Fallback: falls objectList leer ist oder keine IOs erkannt wurden.
    # Das ist bei manchen bacnet-stack-Ausgabeformaten oder Geräten nötig.
    if not io_objects:
        io_objects = probe_io_points(stack_dir, iface, port, device_id, max_instance=32)

    points = []
    for obj_type, instance in io_objects:
        points.append(read_object_info(stack_dir, iface, port, device_id, obj_type, instance, include_present_value=True))

    return sorted(points, key=lambda x: (x["object_type"], x["instance"]))


def generate_ede(
    stack_dir: str,
    iface: str,
    port: int,
    device_id: int,
    output_path: Path,
    yabe_nul: bool = False,
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    device_info = read_device_info(stack_dir, iface, port, device_id)
    objects = read_object_list(stack_dir, iface, port, device_id)
    if not objects:
        # Fallback: Device + erkannte IO-Punkte per Probe.
        objects = [(8, device_id)] + probe_io_points(stack_dir, iface, port, device_id, max_instance=32)

    rows = []
    for obj_type, instance in objects:
        info = read_object_info(stack_dir, iface, port, device_id, obj_type, instance, include_present_value=True)
        object_type_name = OBJECT_TYPES.get(obj_type, str(obj_type))

        # EDE columns based on common EDE/YABE style.
        row = {
            "keyname": f"{object_type_name}_{instance}",
            "device obj.-instance": str(device_id),
            "object-name": info.get("object_name") or f"{object_type_name}_{instance}",
            "object-type": str(obj_type),
            "object-instance": str(instance),
            "description": info.get("description", ""),
            "present-value-default": info.get("present_value", ""),
            "min-present-value": info.get("min_present_value", ""),
            "max-present-value": info.get("max_present_value", ""),
            "settable": "1" if obj_type in (1, 2, 4, 5) else "0",
            "supports COV": "",
            "hi-limit": "",
            "low-limit": "",
            "state-text-reference": "",
            "unit-code": info.get("units", ""),
            "vendor-specific-address": "",
            "notification-class": "",
            "function": "",
            "comment": "",
        }
        rows.append(row)

    # Put device object first if present.
    rows.sort(key=lambda r: (0 if int(r["object-type"]) == 8 else 1, int(r["object-type"]), int(r["object-instance"])))

    headers = [
        "keyname",
        "device obj.-instance",
        "object-name",
        "object-type",
        "object-instance",
        "description",
        "present-value-default",
        "min-present-value",
        "max-present-value",
        "settable",
        "supports COV",
        "hi-limit",
        "low-limit",
        "state-text-reference",
        "unit-code",
        "vendor-specific-address",
        "notification-class",
        "function",
        "comment",
    ]

    delimiter = "\0" if yabe_nul else ";"

    with output_path.open("w", newline="", encoding="utf-8") as f:
        f.write("# EDE file generated by bacnet_flask_tool\n")
        f.write(f"# Device-ID: {device_id}\n")
        if device_info.get("object_name"):
            f.write(f"# Device-Name: {device_info['object_name']}\n")
        if device_info.get("vendor_name"):
            f.write(f"# Vendor: {device_info['vendor_name']}\n")
        if device_info.get("model_name"):
            f.write(f"# Model: {device_info['model_name']}\n")
        writer = csv.DictWriter(f, fieldnames=headers, delimiter=delimiter, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)

    return output_path


def devices_to_json(devices: List[BacnetDevice]) -> List[Dict[str, Any]]:
    return [asdict(d) for d in devices]


def devices_from_json(data: List[Dict[str, Any]]) -> List[BacnetDevice]:
    return [BacnetDevice(**d) for d in data]
