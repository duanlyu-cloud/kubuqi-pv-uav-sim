#!/usr/bin/env python3
"""KUBUSH-PV-01 (013) Stage B -- SolidWorks parametric build: M10/M11/M09/M12/M05.

Route decision (2026-12-18): SolidWorks 2022 is the authoritative CAD tool,
Blender (later stages) does rendering/animation/Gazebo meshes. STEP exported
here is the exchange format between them.

WHAT THIS SCRIPT DOES
  Reads ONLY configs/dimensions.yaml (+ the ASSUMPTIONS block below), drives
  SolidWorks 2022 through its COM API (pywin32), builds concept-level
  parametric parts for modules M10 frame, M11 tracks, M09 battery tray+pack,
  M12 underbody and M05 shell, assembles them into one .SLDASM, and exports
  per-part .SLDPRT/.STEP plus assembly .SLDASM/.STEP under exports/stageB/.
  A manifest.json records dimensions used, assumptions, part list, raw mass
  properties and every error (one bad part never kills the whole run).

REQUIREMENTS (see reports/stageB_runbook.md for the full first-run checklist)
  * Windows + SolidWorks 2022 installed AND licence activated (open the GUI
    once before the first scripted run).
  * A 64-bit CPython with pywin32 (win32com). The script does NOT run inside
    SolidWorks' own interpreter; it talks to a running/started SW instance.
  * No PyYAML needed: a minimal parser reads the flat keys of dimensions.yaml.

COORDINATES (read this before trusting any placement)
  Vehicle frame (project convention): +X forward, +Y left, +Z up, mm.
  SolidWorks world axes used for every placement in this script:
      SW.x = vehicle Y (left)     SW.y = vehicle Z (up)     SW.z = vehicle X (forward)
  This is a cyclic permutation (determinant +1, no mirroring).
  Parts are modelled in LOCAL form and placed by translation only:
    - "top-plane boxes": sketch rectangle (lateral x forward) on the Top
      plane, extruded upward                  -> local z-up 0..height
    - "right-plane profiles" (track band, shell): sketch in the (forward,up)
      plane, extruded toward vehicle +Y       -> local y 0..width
    - "cylinders" (wheels/motors): circle on the Right plane at local origin,
      extruded toward vehicle +Y.
  Assembly offsets in the module builders below convert each local part to
  its vehicle position. If a first run shows a mirrored/rotated part (sketch
  plane axis directions vary by template/locale), fix the OFFSETS / signs in
  one place (veh2sw + local-origin comments) -- do not change dimensions.yaml.

STAGE B SCOPE / HONEST LIMITS
  Concept-level equivalent geometry for the five Stage-B modules, sufficient
  for envelope, mass-budget and downstream exchange. NOT included yet:
  dock cavity/opening in the shell (Stage C), service doors/vents/sensor
  bosses (Stage D), detailed suspension links, welds, fasteners, fillets.
  Envelopes are placed to satisfy: shell bottom (z=460) sits on frame rails
  (top z=460); track top (z=440) clears the shell; battery tray stacks on the
  frame cross-members; skid plate bottom face = ground_clearance_mm.
"""
import json
import os
import sys
import traceback

try:
    import win32com.client as win32com
except Exception:  # pragma: no cover - handled with a clear message in main()
    win32com = None

MM = 0.001  # SolidWorks API works in metres
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_DIMS = os.path.join(ROOT, "configs", "dimensions.yaml")
STAGEB_OUT = os.path.join(ROOT, "exports", "stageB")

# ----------------------------------------------------------------------------
# Stage-B assumptions. These are NOT in dimensions.yaml (concept parameters
# the reference drawing does not dimension). Every value is recorded in the
# manifest. Promote any of them into dimensions.yaml only via its changelog.
# ----------------------------------------------------------------------------
ASSUMPTIONS = {
    "track_height_mm": 440,          # overall track loop height (bottom z=0)
    "track_band_thickness_mm": 40,   # belt band radial thickness
    "end_wheel_radius_mm": 170,      # drive/idler at track ends
    "road_wheel_radius_mm": 85,      # 5 per side
    "road_wheel_xs_mm": [-480, -240, 0, 240, 480],
    "drive_motor_radius_mm": 95,     # placeholder coaxial motor cylinders
    "drive_motor_length_mm": 240,
    "frame_length_mm": 1700,
    "frame_rail_width_mm": 120,      # lateral section
    "frame_rail_height_mm": 160,     # vertical section
    "frame_rail_centre_y_mm": 520,   # inside the tracks
    "frame_rail_bottom_z_mm": 300,
    "cross_member_xs_mm": [-700, -233, 233, 700],
    "cross_member_width_mm": 1160,   # lateral span, overlaps rails (concept)
    "cross_member_depth_mm": 100,    # forward size
    "cross_member_height_mm": 120,
    "cross_member_bottom_z_mm": 320,
    "bumper_width_mm": 1400,
    "bumper_depth_mm": 80,           # forward size
    "bumper_height_mm": 80,
    "bumper_centre_z_mm": 430,
    "tow_hook_size_mm": [140, 50, 50],   # forward x lateral x up
    "battery_tray_size_mm": [900, 1040, 30],    # forward x lateral x up
    "battery_pack_size_mm": [840, 980, 180],    # forward x lateral x up
    "battery_tray_bottom_z_mm": 470,
    "battery_guard_size_mm": [920, 1040, 6],    # forward x lateral x up
    "battery_guard_bottom_z_mm": 462,
    "skid_plate_size_mm": [1700, 1100, 8],      # forward x lateral x up
    "shell_length_mm": 2000,
    "shell_width_mm": 1480,
    "shell_bottom_z_mm": 460,        # = frame rail top (300+160)
    "shell_top_z_mm": 1040,          # dock-cover structure (Stage C) builds above this
    "shell_nose_break_x_mm": 620,    # forward x where the sloped nose meets the roof
    "shell_nose_break_z_mm": 720,
}

PLANE_NAMES = {
    "front": ["Front Plane", "Front", "前视基准面", "前视"],
    "top": ["Top Plane", "Top", "上视基准面", "上视"],
    "right": ["Right Plane", "Right", "右视基准面", "右视"],
}


def load_dimensions(path):
    """Minimal parser: top-level scalar keys of dimensions.yaml only."""
    dims = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if line[0] in " \t-":
                continue  # nested section content: not needed in Stage B
            if ":" not in line:
                continue
            key, _, val = line.partition(":")
            val = val.split("#")[0].strip().strip('"').strip("'")
            if val == "":
                continue
            key = key.strip()
            try:
                dims[key] = int(val)
            except ValueError:
                try:
                    dims[key] = float(val)
                except ValueError:
                    dims[key] = val
    required = [
        "vehicle_length_mm", "vehicle_width_mm", "vehicle_height_mm",
        "track_width_mm", "track_contact_length_mm", "ground_clearance_mm",
        "landing_pad_length_mm", "landing_pad_width_mm",
        "target_total_mass_kg", "battery_voltage_v", "battery_capacity_ah",
        "motor_rated_power_kw", "motor_count", "uav_count",
    ]
    missing = [k for k in required if k not in dims]
    if missing:
        raise ValueError("dimensions.yaml missing keys: %s" % ", ".join(missing))
    return dims


def veh2sw(x_mm, y_mm, z_mm):
    """Vehicle (fwd,left,up) mm -> SolidWorks (x,y,z) metres for placement."""
    return (y_mm * MM, z_mm * MM, x_mm * MM)


class SolidWorks(object):
    """Thin, defensive wrapper around the SolidWorks COM API."""

    def __init__(self):
        if win32com is None:
            raise RuntimeError(
                "pywin32 (win32com) is not importable in this Python. "
                "Install it (pip install pywin32) into a 64-bit CPython, "
                "then re-run. See reports/stageB_runbook.md."
            )
        try:
            self.app = win32com.GetActiveObject("SldWorks.Application")
        except Exception:
            self.app = win32com.Dispatch("SldWorks.Application")
        # First runs are far easier with the GUI visible; flip to the
        # property below once the pipeline is stable on your machine.
        try:
            self.app.Visible = True
        except Exception:
            pass
        self.errors = []

    # -- templates -----------------------------------------------------------
    def _template_candidates(self, kind):
        pref = 9 if kind == "part" else 10  # swDefaultTemplatePart/Assembly
        out = []
        try:
            val = self.app.GetUserPreferenceStringValue(pref)
            if val:
                out.append(val)
        except Exception:
            pass
        roots = [
            os.environ.get("SOLIDWORKS_TEMPLATE_DIR", ""),
            r"C:\ProgramData\SOLIDWORKS\SOLIDWORKS 2022\templates",
            r"C:\Program Files\SOLIDWORKS Corp\SOLIDWORKS\data\templates",
        ]
        roots = [r for r in roots if r]
        ext = ".prtdot" if kind == "part" else ".asmdot"
        for root in roots:
            if os.path.isdir(root):
                for name in sorted(os.listdir(root)):
                    if name.lower().endswith(ext):
                        out.append(os.path.join(root, name))
        return out

    def new_document(self, kind):
        last_err = None
        for tpl in self._template_candidates(kind):
            try:
                doc = self.app.NewDocument(tpl, 0, 0, 0)
                if doc is not None:
                    return doc
            except Exception as exc:  # noqa: BLE001 - keep trying templates
                last_err = exc
        raise RuntimeError(
            "Could not create a %s document from any template (last error: %r). "
            "Open a blank part/assembly once in the GUI so templates exist, "
            "or set the default template paths in SW options." % (kind, last_err)
        )

    # -- sketch helpers --------------------------------------------------------
    def _select_plane(self, doc, kind):
        doc.ClearSelection2(True)
        for name in PLANE_NAMES[kind]:
            try:
                if doc.SelectByID2(name, "PLANE", 0, 0, 0, False, 0, None, 0):
                    return name
            except Exception:
                continue
        raise RuntimeError("Plane %r not selectable (tried %s)" % (kind, PLANE_NAMES[kind]))

    def _begin_sketch(self, doc, plane_kind):
        self._select_plane(doc, plane_kind)
        sm = doc.SketchManager
        try:
            sm.InsertSketch(True, False)
        except Exception:
            sm.InsertSketch(True)

    def _end_sketch(self, doc):
        doc.SketchManager.InsertSketch(True)

    def _line(self, doc, x1, y1, x2, y2):
        doc.SketchManager.AddLine(x1 * MM, y1 * MM, 0.0, x2 * MM, y2 * MM, 0.0)

    def sketch_rectangle(self, doc, plane_kind, u_mm, v_mm):
        """Axis-aligned rectangle centred on the sketch origin (u x v, mm)."""
        self._begin_sketch(doc, plane_kind)
        a, b = u_mm / 2.0, v_mm / 2.0
        self._line(doc, -a, -b, a, -b)
        self._line(doc, a, -b, a, b)
        self._line(doc, a, b, -a, b)
        self._line(doc, -a, b, -a, -b)
        self._end_sketch(doc)

    def sketch_circle(self, doc, plane_kind, cx_mm, cy_mm, r_mm):
        self._begin_sketch(doc, plane_kind)
        doc.SketchManager.AddCircleByRadius(cx_mm * MM, cy_mm * MM, 0.0, r_mm * MM)
        self._end_sketch(doc)

    def sketch_polygon(self, doc, plane_kind, points_mm):
        """Closed polyline through points [(u,v), ...] in mm."""
        self._begin_sketch(doc, plane_kind)
        n = len(points_mm)
        for i in range(n):
            x1, y1 = points_mm[i]
            x2, y2 = points_mm[(i + 1) % n]
            self._line(doc, x1, y1, x2, y2)
        self._end_sketch(doc)

    def sketch_track_band(self, doc, cx_mm, r_out_mm, r_in_mm, zc_mm):
        """Stadium band (two closed stadium contours) in (forward, up) mm.

        Centres at x=+/-cx_mm, z=zc_mm. Outer radius r_out, inner r_in.
        Two nested closed contours -> extrude produces a belt-like band
        with a hollow interior (wheels stay visible/accessible).
        """
        sm = doc.SketchManager
        self._begin_sketch(doc, "right")
        for r in (r_out_mm, r_in_mm):
            top_z, bot_z = zc_mm + r, zc_mm - r
            # top run, right arc, bottom run, left arc (all in metres)
            sm.AddLine(-cx_mm * MM, top_z * MM, 0.0, cx_mm * MM, top_z * MM, 0.0)
            sm.AddArcOfCircle(
                cx_mm * MM, zc_mm * MM, 0.0,
                (cx_mm + r) * MM, zc_mm * MM, 0.0,
                cx_mm * MM, top_z * MM, 0.0,
                cx_mm * MM, bot_z * MM, 0.0,
                True,
            )
            sm.AddLine(cx_mm * MM, bot_z * MM, 0.0, -cx_mm * MM, bot_z * MM, 0.0)
            sm.AddArcOfCircle(
                -cx_mm * MM, zc_mm * MM, 0.0,
                (-cx_mm - r) * MM, zc_mm * MM, 0.0,
                -cx_mm * MM, bot_z * MM, 0.0,
                -cx_mm * MM, top_z * MM, 0.0,
                True,
            )
        self._end_sketch(doc)

    # -- features / documents --------------------------------------------------
    def extrude(self, doc, depth_mm):
        fm = doc.FeatureManager
        depth_m = depth_mm * MM
        feat = None
        try:
            # Blind extrusion away from the sketch plane (macro-recorded form).
            feat = fm.FeatureExtrusion2(
                True, False, True, 0, 0, depth_m, 0.0,
                False, False, False, False, 0.0, 0.0,
                False, False, False, False, True, True, True, 0, 0, False,
            )
        except Exception:
            feat = None
        if feat is None:
            raise RuntimeError("Extrude failed (FeatureExtrusion2 returned None)")
        try:
            doc.ForceRebuild3(0)
        except Exception:
            pass
        return feat

    def save(self, doc, path):
        folder = os.path.dirname(path)
        if folder and not os.path.isdir(folder):
            os.makedirs(folder)
        ok = None
        try:
            ok = doc.SaveAs3(path, 0, 1)  # silent, current version
        except Exception:
            ok = None
        if not ok or not os.path.isfile(path):
            doc.SaveAs(path)
        if not os.path.isfile(path):
            raise RuntimeError("Save failed: %s" % path)
        return path

    def close(self, doc):
        try:
            self.app.CloseDoc(doc.GetTitle())
        except Exception:
            pass

    def mass_properties_raw(self, doc):
        """Best effort: record whatever the API returns (SI units)."""
        for getter in ("GetMassProperties",):
            try:
                raw = getattr(doc, getter)(False)
                return [float(v) for v in raw]
            except Exception:
                continue
        return None

    def add_component(self, asm, part_path, veh_offset_mm):
        """Add part to assembly at vehicle offset (x fwd, y left, z up) mm.

        The part's local origin/extrusion conventions are accounted for by
        the caller-supplied offset (see module builders).
        """
        x, y, z = veh2sw(*veh_offset_mm)
        comp = asm.AddComponent4(part_path, "", x, y, z)
        if comp is None:
            raise RuntimeError("AddComponent4 failed for %s" % part_path)
        # Pin the exact transform (identity rotation + translation).
        try:
            mu = self.app.GetMathUtility()
            rot = [1, 0, 0, 0, 1, 0, 0, 0, 1]
            arr = rot + [x, y, z] + [0, 0, 0, 1]
            comp.Transform2 = mu.CreateTransform(arr)
        except Exception:
            pass  # initial placement from AddComponent4 may already be right
        return comp


# ----------------------------------------------------------------------------
# Part builders. Each returns (sldprt_path, step_path).
# ----------------------------------------------------------------------------

def _finish_part(sw, doc, name, module_dir, step_dir, manifest):
    doc_path = os.path.join(module_dir, name + ".SLDPRT")
    step_path = os.path.join(step_dir, name + ".STEP")
    raw_mp = None
    try:
        raw_mp = sw.mass_properties_raw(doc)
    except Exception:
        raw_mp = None
    sw.save(doc, doc_path)
    sw.save(doc, step_path)
    sw.close(doc)
    manifest["parts"].append(
        {"name": name, "sldprt": doc_path, "step": step_path,
         "mass_properties_raw": raw_mp}
    )
    return doc_path


def build_box(sw, name, plane_kind, u_mm, v_mm, depth_mm,
              module_dir, step_dir, manifest):
    """Generic box: rectangle sketch on plane_kind, extrude depth_mm.

    plane_kind 'top':   u=vehicle Y (lateral), v=vehicle X (forward),
                        extrude = vehicle Z (up), local z 0..depth
    plane_kind 'right': u=vehicle X (forward), v=vehicle Z (up),
                        extrude = vehicle Y (left), local y 0..depth
    Sketch is centred on the plane origin.
    """
    doc = sw.new_document("part")
    try:
        sw.sketch_rectangle(doc, plane_kind, u_mm, v_mm)
        sw.extrude(doc, depth_mm)
        return _finish_part(sw, doc, name, module_dir, step_dir, manifest)
    except Exception:
        sw.close(doc)
        raise


def build_cylinder(sw, name, radius_mm, depth_mm,
                   module_dir, step_dir, manifest):
    """Cylinder: circle on Right plane at origin, extruded toward +vehicle Y."""
    doc = sw.new_document("part")
    try:
        sw.sketch_circle(doc, "right", 0.0, 0.0, radius_mm)
        sw.extrude(doc, depth_mm)
        return _finish_part(sw, doc, name, module_dir, step_dir, manifest)
    except Exception:
        sw.close(doc)
        raise


def build_track_band(sw, name, dims, module_dir, step_dir, manifest):
    cx = dims["track_contact_length_mm"] / 2.0
    r_out = ASSUMPTIONS["track_height_mm"] / 2.0
    r_in = r_out - ASSUMPTIONS["track_band_thickness_mm"]
    zc = r_out  # band bottom sits on z=0 (ground)
    doc = sw.new_document("part")
    try:
        sw.sketch_track_band(doc, cx, r_out, r_in, zc)
        sw.extrude(doc, dims["track_width_mm"])
        return _finish_part(sw, doc, name, module_dir, step_dir, manifest)
    except Exception:
        sw.close(doc)
        raise


def build_shell(sw, name, module_dir, step_dir, manifest):
    """Side-profile shell: sloped nose, flat roof (dock opening is Stage C)."""
    L = ASSUMPTIONS["shell_length_mm"] / 2.0
    zb = ASSUMPTIONS["shell_bottom_z_mm"]
    zt = ASSUMPTIONS["shell_top_z_mm"]
    xb = ASSUMPTIONS["shell_nose_break_x_mm"]
    zn = ASSUMPTIONS["shell_nose_break_z_mm"]
    pts = [(-L, zb), (L, zb), (L, zn), (xb, zt), (-L, zt)]
    doc = sw.new_document("part")
    try:
        sw.sketch_polygon(doc, "right", pts)
        sw.extrude(doc, ASSUMPTIONS["shell_width_mm"])
        return _finish_part(sw, doc, name, module_dir, step_dir, manifest)
    except Exception:
        sw.close(doc)
        raise


def build_stage_b(sw, dims, manifest):
    """Build all Stage-B parts + assembly. Returns (asm_path, asm_step)."""
    comp = os.path.join(ROOT, "cad", "components")
    dirs = {
        "M05": os.path.join(comp, "M05_body_shell"),
        "M09": os.path.join(comp, "M09_battery"),
        "M10": os.path.join(comp, "M10_frame"),
        "M11": os.path.join(comp, "M11_tracks"),
        "M12": os.path.join(comp, "M12_underbody"),
    }
    step_dir = os.path.join(STAGEB_OUT, "step")
    placements = []  # (part_path, vehicle_offset_mm, label)

    def attempt(label, fn):
        try:
            return fn()
        except Exception:
            manifest["errors"].append(
                {"step": label, "traceback": traceback.format_exc()})
            print("ERROR in %s (continuing)" % label)
            return None

    A = ASSUMPTIONS
    tw = dims["track_width_mm"]
    track_cy = (dims["vehicle_width_mm"] - tw) / 2.0  # 685 mm from centreline
    zc = A["track_height_mm"] / 2.0

    # --- M11 tracks (left/right belts, end wheels, road wheels, motors) ---
    for side, sgn in (("L", 1), ("R", -1)):
        belt = attempt("M11 belt %s" % side, lambda s=side: build_track_band(
            sw, "M11_track_belt_%s" % s, dims, dirs["M11"], step_dir, manifest))
        if belt:
            # local: profile already in vehicle (x,z); extrude y 0..230
            placements.append((belt, (0.0, sgn * track_cy - tw / 2.0, 0.0),
                               "M11 belt %s" % side))
        for tag, xx in (("front", dims["track_contact_length_mm"] / 2.0),
                        ("rear", -dims["track_contact_length_mm"] / 2.0)):
            wheel = attempt("M11 end wheel %s %s" % (side, tag),
                            lambda s=side, t=tag: build_cylinder(
                                sw, "M11_end_wheel_%s_%s" % (s, t),
                                A["end_wheel_radius_mm"], 180,
                                dirs["M11"], step_dir, manifest))
            if wheel:
                placements.append((wheel, (xx, sgn * track_cy - 90.0, zc),
                                   "M11 end wheel %s %s" % (side, tag)))
        road = attempt("M11 road wheel %s" % side, lambda s=side: build_cylinder(
            sw, "M11_road_wheel_%s" % s, A["road_wheel_radius_mm"], 120,
            dirs["M11"], step_dir, manifest))
        if road:
            for xx in A["road_wheel_xs_mm"]:
                placements.append((road, (float(xx), sgn * track_cy - 60.0,
                                          float(A["road_wheel_radius_mm"])),
                                   "M11 road wheel %s x=%s" % (side, xx)))
        motor = attempt("M11 drive motor %s" % side, lambda s=side: build_cylinder(
            sw, "M11_drive_motor_%s" % s, A["drive_motor_radius_mm"],
            A["drive_motor_length_mm"], dirs["M11"], step_dir, manifest))
        if motor:
            # coaxial with rear end wheel, extending from the belt inner
            # face toward the vehicle centreline
            motor_cy = sgn * (track_cy - tw / 2.0
                              - A["drive_motor_length_mm"] / 2.0)
            y0 = motor_cy - A["drive_motor_length_mm"] / 2.0
            placements.append((motor, (-dims["track_contact_length_mm"] / 2.0,
                                       y0, zc), "M11 motor %s" % side))

    # --- M10 frame ----------------------------------------------------------
    rail = attempt("M10 rail", lambda: build_box(
        sw, "M10_frame_rail", "top",
        A["frame_rail_width_mm"], A["frame_length_mm"], A["frame_rail_height_mm"],
        dirs["M10"], step_dir, manifest))
    if rail:
        for sgn in (1, -1):
            placements.append((rail, (0.0, float(sgn * A["frame_rail_centre_y_mm"]),
                                      float(A["frame_rail_bottom_z_mm"])),
                               "M10 rail y=%+d" % (sgn * A["frame_rail_centre_y_mm"])))
    cross = attempt("M10 cross member", lambda: build_box(
        sw, "M10_cross_member", "top",
        A["cross_member_width_mm"], A["cross_member_depth_mm"],
        A["cross_member_height_mm"], dirs["M10"], step_dir, manifest))
    if cross:
        for xx in A["cross_member_xs_mm"]:
            placements.append((cross, (float(xx), 0.0,
                                       float(A["cross_member_bottom_z_mm"])),
                               "M10 cross x=%s" % xx))
    bumper = attempt("M10 bumper", lambda: build_box(
        sw, "M10_bumper", "top",
        A["bumper_width_mm"], A["bumper_depth_mm"], A["bumper_height_mm"],
        dirs["M10"], step_dir, manifest))
    if bumper:
        half_len = dims["vehicle_length_mm"] / 2.0
        for sgn, tag in ((1, "front"), (-1, "rear")):
            placements.append((bumper, (sgn * (half_len - A["bumper_depth_mm"] / 2.0),
                                        0.0,
                                        float(A["bumper_centre_z_mm"]
                                              - A["bumper_height_mm"] / 2.0)),
                               "M10 bumper %s" % tag))
    th = A["tow_hook_size_mm"]  # [forward, lateral, up]
    hook = attempt("M10 tow hook", lambda: build_box(
        sw, "M10_tow_hook", "top", th[1], th[0], th[2],
        dirs["M10"], step_dir, manifest))
    if hook:
        placements.append((hook, (dims["vehicle_length_mm"] / 2.0 - th[0] / 2.0,
                                  0.0, 280.0), "M10 tow hook front"))

    # --- M09 battery tray + pack -------------------------------------------
    tray_sz = A["battery_tray_size_mm"]      # fwd, lat, up
    tray = attempt("M09 tray", lambda: build_box(
        sw, "M09_battery_tray", "top", tray_sz[1], tray_sz[0], tray_sz[2],
        dirs["M09"], step_dir, manifest))
    if tray:
        placements.append((tray, (0.0, 0.0,
                                  float(A["battery_tray_bottom_z_mm"])),
                           "M09 tray"))
    pack_sz = A["battery_pack_size_mm"]
    pack = attempt("M09 pack", lambda: build_box(
        sw, "M09_battery_pack", "top", pack_sz[1], pack_sz[0], pack_sz[2],
        dirs["M09"], step_dir, manifest))
    if pack:
        placements.append((pack, (0.0, 0.0,
                                  float(A["battery_tray_bottom_z_mm"] + tray_sz[2])),
                           "M09 pack"))

    # --- M12 underbody --------------------------------------------------------
    skid_sz = A["skid_plate_size_mm"]
    skid = attempt("M12 skid plate", lambda: build_box(
        sw, "M12_skid_plate", "top", skid_sz[1], skid_sz[0], skid_sz[2],
        dirs["M12"], step_dir, manifest))
    if skid:
        placements.append((skid, (0.0, 0.0,
                                  float(dims["ground_clearance_mm"])),
                           "M12 skid plate"))
    guard_sz = A["battery_guard_size_mm"]
    guard = attempt("M12 battery guard", lambda: build_box(
        sw, "M12_battery_guard", "top", guard_sz[1], guard_sz[0], guard_sz[2],
        dirs["M12"], step_dir, manifest))
    if guard:
        placements.append((guard, (0.0, 0.0,
                                   float(A["battery_guard_bottom_z_mm"])),
                           "M12 battery guard"))

    # --- M05 shell (solid side-profile equivalent; dock opening = Stage C) --
    shell = attempt("M05 shell", lambda: build_shell(
        sw, "M05_body_shell", dirs["M05"], step_dir, manifest))
    if shell:
        placements.append((shell, (0.0, -A["shell_width_mm"] / 2.0, 0.0),
                           "M05 shell"))

    # --- Assembly -------------------------------------------------------------
    asm_doc = sw.new_document("assembly")
    placed = []
    for path, off, label in placements:
        try:
            sw.add_component(asm_doc, path, off)
            placed.append({"label": label, "part": path,
                           "vehicle_offset_mm": list(off)})
        except Exception:
            manifest["errors"].append(
                {"step": "place %s" % label,
                 "traceback": traceback.format_exc()})
            print("ERROR placing %s (continuing)" % label)
    try:
        asm_doc.ForceRebuild3(0)
    except Exception:
        pass
    asm_dir = os.path.join(ROOT, "cad", "assembly")
    if not os.path.isdir(asm_dir):
        os.makedirs(asm_dir)
    asm_path = os.path.join(asm_dir, "KUBUSH-PV-01_StageB.SLDASM")
    asm_step = os.path.join(step_dir, "KUBUSH-PV-01_StageB.STEP")
    manifest["assembly_raw_mass_properties"] = sw.mass_properties_raw(asm_doc)
    sw.save(asm_doc, asm_path)
    sw.save(asm_doc, asm_step)
    sw.close(asm_doc)
    manifest["placements"] = placed
    return asm_path, asm_step


def main(argv):
    dims_path = DEFAULT_DIMS
    args = list(argv)
    if "--dims" in args:
        i = args.index("--dims")
        dims_path = args[i + 1]
    dims = {}
    manifest = {
        "project": "KUBUSH-PV-01",
        "stage": "B",
        "tool": "SolidWorks 2022 via COM (pywin32)",
        "dimensions_source": dims_path,
        "dimensions_used": dims,
        "assumptions": ASSUMPTIONS,
        "coordinate_mapping": "SW(x,y,z) = vehicle(left, up, forward); "
                              "placement offsets in vehicle mm (fwd,left,up)",
        "parts": [],
        "placements": [],
        "errors": [],
        "notes": [
            "Shell is a solid side-profile equivalent in Stage B; dock "
            "opening/cavity is Stage C (M02/M03/M04), doors/vents Stage D.",
            "ISSUE-001 remains open: ground_clearance_mm adopted as-is from "
            "dimensions.yaml (220); drawing labels 230 - see audit report.",
        ],
    }
    asm_path = asm_step = None
    try:
        dims = load_dimensions(dims_path)
        manifest["dimensions_used"] = dims
        sw = SolidWorks()
        asm_path, asm_step = build_stage_b(sw, dims, manifest)
    except Exception:
        manifest["errors"].append(
            {"step": "main (dims load / SolidWorks init / assembly)",
             "traceback": traceback.format_exc()})
        traceback.print_exc()
    manifest["assembly_sldasm"] = asm_path
    manifest["assembly_step"] = asm_step
    manifest["error_count"] = len(manifest["errors"])

    if not os.path.isdir(STAGEB_OUT):
        os.makedirs(STAGEB_OUT)
    manifest_path = os.path.join(STAGEB_OUT, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2, ensure_ascii=False)
    print("Stage B %s. Parts: %d, placed: %d, errors: %d"
          % ("done" if manifest["error_count"] == 0 else "FAILED",
             len(manifest["parts"]), len(manifest["placements"]),
             manifest["error_count"]))
    print("Assembly:", asm_path)
    print("STEP    :", asm_step)
    print("Manifest:", manifest_path)
    return 0 if manifest["error_count"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
