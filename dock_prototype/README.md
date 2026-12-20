# KUBUSH-PV-01 · Tracked Mobile UAV Dock Prototype

Parameterized 3D digital prototype for a tracked mobile UAV dock tailored to soft-sand, wide-area desert PV inspection operations. All primary dimensions, materials, and subsystem definitions are driven by a single YAML configuration source (`configs/dimensions.yaml`).

## Structure

- `configs/`
  - `dimensions.yaml` — Single source of truth for chassis, landing pad (`1200 × 1200 mm`), hatch travel, and sensor mounts.
  - `materials.yaml` — Material definitions distinguishing assumed vs. datasheet properties.
  - `components.yaml` — Subsystem breakdown (`M01`–`M12`).
- `scripts/`
  - `check_env.py` — Stdlib-only environment probe for Blender, SolidWorks/FreeCAD, Python, and GPU.
  - `build_blender_dock.py` — Scripted Blender generator exporting `.blend`, animated `.glb`, and preview PNG.
  - `build_cad_stageB.py` — Parametric SolidWorks API builder for chassis/frame/battery/shell (Windows + SolidWorks 2022+).
- `exports/`
  - `KUBUSH-PV-01_stageC.glb` — Lightweight animated glTF model (sliding hatch open/close + quadrotor takeoff/landing).
  - `stageC_manifest.json` — Geometry feature list, animation frames, and simulation assumptions.
- `renders/`
  - `KUBUSH-PV-01_stageC.png` — Preview render of the parametric dock prototype.

## Quick Commands

```powershell
# 1) Check local CAD / Blender availability (stdlib only)
python dock_prototype/scripts/check_env.py

# 2) Regenerate Blender prototype & animated GLB (requires Blender 4.5 / 5.x)
blender --background --python dock_prototype/scripts/build_blender_dock.py
```

Set `SOLIDWORKS_TEMPLATE_DIR` if using custom SolidWorks template paths.

## Scope & Safety Notice

This model is a **simulation and visualization digital prototype**, not manufacturing drawings or certified mechanical hardware. Structural strength, IP ingress rating, slope climb limit, mass/CG, ground pressure, battery endurance, and real-world precision landing have not been physically tested.
