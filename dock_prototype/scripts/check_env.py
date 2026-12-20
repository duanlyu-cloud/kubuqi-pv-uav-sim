#!/usr/bin/env python3
"""KUBUSH-PV-01 (013) Stage-A environment checker.

Stdlib only, Python >=3.8. Run with any CPython:
    python scripts/check_env.py            # human-readable report
    python scripts/check_env.py --json     # machine-readable report

It only *reads* the environment (paths, versions, free disk). It installs
nothing and modifies nothing. Exit code is 0 unless --strict is given and a
required tool (FreeCAD or Blender) is missing.
"""
import json
import platform
import shutil
import subprocess
import sys
from pathlib import Path

KNOWN_PATHS = {
    "blender": [
        r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe",
        r"C:\Program Files\Blender Foundation\Blender 4.5\blender.exe",
        r"C:\Program Files\Blender Foundation\Blender 4.2\blender.exe",
    ],
    "freecad": [
        r"C:\Program Files\FreeCAD 1.1\bin\FreeCADCmd.exe",
        r"C:\Program Files\FreeCAD 1.0\bin\FreeCADCmd.exe",
        r"C:\Program Files\FreeCAD\bin\FreeCADCmd.exe",
        r"C:\Program Files (x86)\FreeCAD\bin\FreeCADCmd.exe",
    ],
    # SolidWorks + Blender route; override via SOLIDWORKS_EXE env var if installed elsewhere.
    "solidworks": [
        r"C:\Program Files\SOLIDWORKS Corp\SOLIDWORKS\SLDWORKS.exe",
        r"C:\Program Files\SOLIDWORKS Corp\SOLIDWORKS 2022\SLDWORKS.exe",
    ],
}
WHICH_NAMES = {
    "blender": ["blender"],
    "freecadcmd": ["freecadcmd", "FreeCADCmd"],
    "freecad": ["freecad", "FreeCAD"],
    "solidworks": ["SLDWORKS", "sldworks"],
    "ffmpeg": ["ffmpeg"],
    "git": ["git"],
    "cmake": ["cmake"],
    "wsl": ["wsl"],
}


def probe_version(exe, args):
    """Best-effort first line of `<exe> <args>`; None on any failure."""
    try:
        out = subprocess.run(
            [str(exe)] + args, capture_output=True, text=True, timeout=20
        )
        text = (out.stdout or out.stderr or "").strip().splitlines()
        return text[0].strip() if text else None
    except Exception:
        return None


def find_tool(key, extra_paths):
    found = []
    for name in WHICH_NAMES.get(key, []):
        p = shutil.which(name)
        if p:
            found.append(p)
    for p in extra_paths:
        if Path(p).exists():
            found.append(p)
    # de-duplicate, keep order
    seen, uniq = set(), []
    for p in found:
        if p not in seen:
            seen.add(p)
            uniq.append(p)
    return uniq


def main(argv):
    as_json = "--json" in argv
    strict = "--strict" in argv

    blender_paths = find_tool("blender", KNOWN_PATHS["blender"])
    freecad_paths = find_tool("freecadcmd", KNOWN_PATHS["freecad"]) + find_tool(
        "freecad", KNOWN_PATHS["freecad"]
    )
    solidworks_paths = find_tool("solidworks", KNOWN_PATHS["solidworks"])

    root = Path(__file__).resolve().parent.parent
    try:
        usage = shutil.disk_usage(str(root))
        disk = {
            "root": str(root),
            "total_gb": round(usage.total / 1e9, 1),
            "free_gb": round(usage.free / 1e9, 1),
            "free_percent": round(100.0 * usage.free / usage.total, 1),
        }
    except Exception as exc:  # pragma: no cover
        disk = {"error": str(exc)}

    gpu = probe_version(
        shutil.which("nvidia-smi") or "nvidia-smi",
        ["--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"],
    )

    report = {
        "os": platform.platform(),
        "python": {
            "executable": sys.executable,
            "version": platform.python_version(),
        },
        "blender_paths": blender_paths,
        "blender_version": probe_version(blender_paths[0], ["--version"])
        if blender_paths
        else None,
        "freecad_paths": freecad_paths,
        "solidworks_paths": solidworks_paths,
        "ffmpeg": find_tool("ffmpeg", []),
        "git": find_tool("git", []),
        "cmake": find_tool("cmake", []),
        "wsl_exe": find_tool("wsl", []),
        "gpu_csv": gpu,
        "disk": disk,
        "warnings": [],
    }
    if not freecad_paths and not solidworks_paths:
        report["warnings"].append(
            "No CAD tool found (FreeCAD/SolidWorks): Stage B requires a parametric CAD tool."
        )
    if not solidworks_paths:
        report["warnings"].append(
            "SolidWorks not found at standard paths: set SOLIDWORKS_EXE or install SolidWorks 2022+ for Stage B CAD generation."
        )
    if not blender_paths:
        report["warnings"].append("Blender not found: Stage F rendering needs it.")
    if disk.get("free_gb") is not None and disk["free_gb"] < 40:
        report["warnings"].append(
            "Free disk on project drive is low (<40 GB): FreeCAD + WSL/ROS2 installs may not fit. Free space before installing."
        )

    if as_json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print("KUBUSH-PV-01 environment check")
        print("  OS        :", report["os"])
        print("  Python    :", report["python"]["version"], report["python"]["executable"])
        print("  Blender   :", report["blender_version"] or (blender_paths or "NOT FOUND"))
        print("  FreeCAD   :", freecad_paths or "NOT FOUND")
        print("  SolidWorks:", solidworks_paths or "NOT FOUND")
        print("  ffmpeg    :", report["ffmpeg"] or "NOT FOUND")
        print("  git       :", report["git"] or "NOT FOUND")
        print("  GPU       :", gpu or "nvidia-smi unavailable")
        print("  Disk      :", disk)
        for w in report["warnings"]:
            print("  WARNING   :", w)

    if strict and (not (solidworks_paths or freecad_paths) or not blender_paths):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
