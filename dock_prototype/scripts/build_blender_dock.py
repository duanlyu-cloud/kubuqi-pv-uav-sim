"""Build a concept-level, editable KUBUSH-PV-01 mobile drone nest in Blender.

Blender 5.3 invocation from the 013 project root:
  blender --background --python scripts/build_blender_dock.py
All main envelope dimensions are read from configs/dimensions.yaml. The model
is a simulation/visualization asset, not a manufacturing drawing.
"""
import json
import math
import os
import re
import sys
from pathlib import Path

import bpy
from mathutils import Vector


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIMS_PATH = ROOT / "configs" / "dimensions.yaml"
OUT_BLEND = ROOT / "blender" / "KUBUSH-PV-01_stageC.blend"
OUT_GLB = ROOT / "exports" / "blender" / "KUBUSH-PV-01_stageC.glb"
OUT_RENDER = ROOT / "renders" / "stageC" / "KUBUSH-PV-01_stageC.png"
OUT_MANIFEST = ROOT / "exports" / "blender" / "stageC_manifest.json"


def read_dimensions(path):
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line[0].isspace() or line.lstrip().startswith("#") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        match = re.match(r"\s*(-?\d+(?:\.\d+)?)\b", value)
        if match:
            values[key.strip()] = float(match.group(1))
    required = ("vehicle_length_mm", "vehicle_width_mm", "vehicle_height_mm",
                "track_width_mm", "track_contact_length_mm", "landing_pad_length_mm",
                "landing_pad_width_mm", "ground_clearance_mm")
    missing = [key for key in required if key not in values]
    if missing:
        raise ValueError("dimensions.yaml missing numeric keys: " + ", ".join(missing))
    return {key: values[key] / 1000.0 for key in required}


def clear_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for collection in list(bpy.data.collections):
        if collection.name != "Collection" and collection.users == 0:
            bpy.data.collections.remove(collection)
    scene = bpy.context.scene
    root = scene.collection
    for obj in list(root.objects):
        root.objects.unlink(obj)
    return scene


def collection(name):
    c = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(c)
    return c


def move_to(obj, target):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    target.objects.link(obj)


def material(name, color, metallic=0.0, roughness=0.45):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*color, 1.0)
    nodes=m.node_tree.nodes
    bsdf=next((node for node in nodes if node.type=="BSDF_PRINCIPLED"),None)
    if bsdf is None:
        bsdf=nodes.new("ShaderNodeBsdfPrincipled")
        output=next((node for node in nodes if node.type=="OUTPUT_MATERIAL"),None)
        if output is None: output=nodes.new("ShaderNodeOutputMaterial")
        m.node_tree.links.new(bsdf.outputs["BSDF"],output.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    return m


def assign(obj, mat):
    obj.data.materials.append(mat)
    return obj


def bevel(obj, width=0.02, segments=3):
    mod = obj.modifiers.new("Soft manufactured edges", "BEVEL")
    mod.width = width
    mod.segments = segments
    mod.profile = 0.5
    obj.modifiers.new("Weighted corner normals", "WEIGHTED_NORMAL")
    return obj


def cube(name, location, dimensions, mat, target, edge=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    o = bpy.context.object
    o.name = name
    o.dimensions = dimensions
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    assign(o, mat)
    move_to(o, target)
    if edge:
        bevel(o, edge)
    return o


def cylinder(name, location, radius, depth, mat, target, rotation=(0, 0, 0), vertices=32):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth,
                                        location=location, rotation=rotation)
    o = bpy.context.object
    o.name = name
    assign(o, mat)
    move_to(o, target)
    bevel(o, min(radius * 0.08, 0.01), 2)
    return o


def sphere(name, location, scale, mat, target):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, location=location)
    o = bpy.context.object
    o.name = name
    o.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    assign(o, mat)
    move_to(o, target)
    return o


def curve_line(name, points, radius, mat, target, cyclic=False):
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = 2
    curve.bevel_depth = radius
    curve.bevel_resolution = 3
    spline = curve.splines.new("POLY")
    spline.points.add(len(points) - 1)
    for p, xyz in zip(spline.points, points):
        p.co = (*xyz, 1)
    spline.use_cyclic_u = cyclic
    obj = bpy.data.objects.new(name, curve)
    target.objects.link(obj)
    assign(obj, mat)
    return obj


def make_track_belt(name, y_center, x_center, z_center, outer_r, inner_r, width, mat, target):
    # Hollow stadium belt, extruded across vehicle width. The open interior
    # keeps the wheel train visible from the side.
    n_arc = 20
    outer = []
    inner = []
    for radius, out in ((outer_r, outer), (inner_r, inner)):
        out.extend([(-x_center + 2*x_center*i/16, z_center + radius) for i in range(17)])
        out.extend([(x_center + radius*math.cos(a), z_center + radius*math.sin(a))
                    for a in [math.pi/2 - math.pi*i/n_arc for i in range(1, n_arc+1)]])
        out.extend([(x_center - 2*x_center*i/16, z_center - radius) for i in range(1, 17)])
        out.extend([(-x_center + radius*math.cos(a), z_center + radius*math.sin(a))
                    for a in [-math.pi/2 - math.pi*i/n_arc for i in range(1, n_arc+1)]])
    count = len(outer)
    verts = []
    for contour in (outer, inner):
        for y in (y_center-width/2, y_center+width/2):
            verts.extend([(x,y,z) for x,z in contour])
    faces = []
    for i in range(count):
        j = (i+1) % count
        # outer and inner walls, plus annular side faces
        faces += [(i,j,count+j,count+i),
                  (2*count+i,3*count+i,3*count+j,2*count+j),
                  (i,2*count+i,2*count+j,j),
                  (count+i,count+j,3*count+j,3*count+i)]
    mesh = bpy.data.meshes.new(name + "Mesh")
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(mat)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    target.objects.link(obj)
    for poly in mesh.polygons:
        poly.use_smooth = True
    obj["module"] = "M11 track belt"
    return obj


def track_path_at(s, center_x, radius):
    straight = 2 * center_x
    arc = math.pi * radius
    total = 2 * straight + 2 * arc
    s %= total
    if s < straight:
        x = -center_x + s
        return x, radius, 1.0, 0.0
    s -= straight
    if s < arc:
        a = math.pi/2 - s/radius
        return center_x + radius*math.cos(a), radius*math.sin(a), math.sin(a), -math.cos(a)
    s -= arc
    if s < straight:
        x = center_x - s
        return x, -radius, -1.0, 0.0
    s -= straight
    a = -math.pi/2 - s/radius
    return -center_x + radius*math.cos(a), radius*math.sin(a), math.sin(a), -math.cos(a)


def add_track_shoes(y_center, center_x, radius, width, count, mat, target):
    total = 4*center_x + 2*math.pi*radius
    for i in range(count):
        x, zoff, dx, dz = track_path_at((i+0.5)*total/count, center_x, radius)
        shoe = cube("M11 tread shoe %02d" % (i+1), (x,y_center,0.22+zoff),
                    (total/count*0.78,width*0.96,0.032), mat, target, edge=0.006)
        shoe.rotation_euler[1] = math.atan2(-dz, dx)
        shoe["module"] = "M11 track shoe"


def add_text(name, body, location, size, mat, target, rotation=(math.pi/2,0,0), align="CENTER"):
    curve = bpy.data.curves.new(name, "FONT")
    curve.body = body
    curve.size = size
    curve.align_x = align
    curve.extrude = 0.0004
    obj = bpy.data.objects.new(name, curve)
    obj.location = location
    obj.rotation_euler = rotation
    target.objects.link(obj)
    assign(obj, mat)
    return obj


def add_camera_pod(name, location, forward=True, target=None):
    group = collection(name)
    x,y,z = location
    body = cube(name+" housing",(x,y,z),(0.18,0.22,0.12),M_DARK,group,0.025)
    lens = sphere(name+" simulated lens",(x+(0.085 if forward else -0.085),y,z-0.01),(0.04,0.06,0.04),M_LENS,group)
    body["simulation_only"] = True
    lens["simulation_only"] = True
    return group


def build_uav(deck_z, dock):
    g = collection("M01 UAV simulation model")
    cx, cy, cz = 0.0, 0.0, deck_z+0.18
    body = cube("M01 UAV central fuselage",(cx,cy,cz),(0.28,0.22,0.11),M_UAV,g,0.035)
    body["simulation_only"] = True
    arm_len=0.43
    for index,(sx,sy) in enumerate(((1,1),(1,-1),(-1,1),(-1,-1)),1):
        end=(cx+sx*arm_len*0.72,cy+sy*arm_len*0.72,cz+0.015)
        arm=cube("M01 arm %d"%index,((cx+end[0])/2,(cy+end[1])/2,cz+0.015),
                 (arm_len*0.94,0.045,0.04),M_UAV,g,0.012)
        arm.rotation_euler[2]=math.atan2(end[1]-cy,end[0]-cx)
        sphere("M01 motor %d"%index,end,(0.055,0.055,0.035),M_DARK,g)
        prop=cube("M01 simulated rotor %d"%index,(end[0],end[1],cz+0.055),(0.28,0.024,0.008),M_ROTOR,g,0.004)
        prop.rotation_euler[2]=math.pi/4 if index%2 else -math.pi/4
        prop["rotor_simulated"] = True
    gimbal=cube("M01 dual sensor gimbal",(cx+0.15,cy,cz-0.09),(0.14,0.12,0.08),M_DARK,g,0.018)
    for sy in (-0.035,0.035):
        sphere("M01 RGB-thermal lens",(cx+0.23,cy+sy,cz-0.09),(0.028,0.023,0.023),M_LENS,g)
    # Animation matches the mobile-nest open/launch sequence. It is a visual
    # simulation, not a validated flight controller trajectory.
    initial_z={obj:obj.location.z for obj in g.objects}
    base_body_z=body.location.z
    for frame,z in ((1,base_body_z),(24,base_body_z),(48,base_body_z+0.54),
                    (96,base_body_z+0.54),(120,base_body_z)):
        delta=z-base_body_z
        for obj in g.objects:
            obj.location.z=initial_z[obj]+delta
            obj.keyframe_insert(data_path="location",frame=frame,group="simulated takeoff")
    return g


def build_model(d):
    scene=clear_scene()
    scene.unit_settings.system="METRIC"
    scene.unit_settings.length_unit="METERS"
    scene.render.engine="BLENDER_EEVEE"
    scene.render.resolution_x=1600
    scene.render.resolution_y=1050
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format="PNG"
    scene.render.film_transparent=False
    scene.render.resolution_percentage=80
    scene.render.image_settings.color_mode="RGBA"
    scene.render.filepath=str(OUT_RENDER)
    scene.render.engine="BLENDER_EEVEE"
    scene.render.image_settings.color_depth="8"
    scene.view_settings.view_transform="AgX"
    scene.render.resolution_percentage=100
    scene.render.engine="BLENDER_EEVEE"
    scene.eevee.taa_render_samples=48
    scene.frame_start=1
    scene.frame_end=120
    scene.render.fps=24
    scene.world.color=(0.12,0.14,0.17)
    scene["model_status"]="simulation visualization concept, not a production design"
    scene["source_dimensions"]="configs/dimensions.yaml"

    global M_BODY,M_DARK,M_TRACK,M_WHEEL,M_PAD,M_WHITE,M_ORANGE,M_METAL,M_LENS,M_UAV,M_ROTOR,M_GLASS,M_GROUND
    M_BODY=material("Body ceramic sand grey",(0.70,0.68,0.61),0.24,0.31)
    M_DARK=material("Graphite coated metal",(0.055,0.067,0.075),0.65,0.28)
    M_TRACK=material("Track rubber",(0.035,0.041,0.046),0.05,0.72)
    M_WHEEL=material("Road wheel alloy",(0.18,0.21,0.23),0.68,0.3)
    M_PAD=material("Landing deck",(0.075,0.09,0.105),0.24,0.42)
    M_WHITE=material("Marking white",(0.89,0.91,0.88),0.02,0.42)
    M_ORANGE=material("Safety orange",(1.0,0.19,0.025),0.1,0.32)
    M_METAL=material("Brushed aluminium",(0.42,0.47,0.49),0.78,0.26)
    M_LENS=material("Simulated camera glass",(0.012,0.12,0.18),0.36,0.15)
    M_UAV=material("Simulated aircraft body",(0.13,0.16,0.17),0.32,0.3)
    M_ROTOR=material("Rotor blade",(0.19,0.22,0.22),0.4,0.32)
    M_GLASS=material("Sensor window",(0.04,0.15,0.18),0.35,0.16)
    M_GROUND=material("Ground neutral",(0.20,0.23,0.22),0.0,0.85)

    chassis=collection("M10 chassis and underbody")
    tracks=collection("M11 tracked running gear")
    hull=collection("M05 body shell")
    dock=collection("M02-M04 sliding roof and landing deck")
    safety=collection("Sensors handles and labels")
    vehicle_l=d["vehicle_length_mm"]; vehicle_w=d["vehicle_width_mm"]
    body_h=d["vehicle_height_mm"]; track_w=d["track_width_mm"]
    pad_l=d["landing_pad_length_mm"]; pad_w=d["landing_pad_width_mm"]
    clearance=d["ground_clearance_mm"]
    track_center_y=(vehicle_w-track_w)/2
    # Chassis skid, rails and cross members.
    cube("M12 central skid plate",(0,0,clearance+0.005),(1.70,1.10,0.035),M_DARK,chassis,0.025)
    for y in (-0.52,0.52):
        cube("M10 longitudinal frame rail",(0,y,0.38),(1.72,0.12,0.16),M_METAL,chassis,0.022)
    for x in (-0.70,-0.24,0.24,0.70):
        cube("M10 cross member",(x,0,0.39),(0.11,1.16,0.12),M_DARK,chassis,0.012)
    # Continuous hollow belts, wheels and discrete shoes.
    track_z=0.22; center_x=0.65; outer_r=0.22; inner_r=0.168
    for side,sgn in (("left",1),("right",-1)):
        yc=sgn*track_center_y
        make_track_belt("M11 %s hollow belt"%side,yc,center_x,track_z,outer_r,inner_r,track_w,M_TRACK,tracks)
        add_track_shoes(yc,center_x,(outer_r+inner_r)/2,track_w,42,M_DARK,tracks)
        for x in (-center_x,center_x):
            cylinder("M11 %s end sprocket"%side,(x,yc,track_z),0.16,track_w*0.72,M_WHEEL,tracks,(math.pi/2,0,0),48)
            cylinder("M11 %s hub cap"%side,(x,yc+sgn*track_w*0.37,track_z),0.08,0.025,M_METAL,tracks,(math.pi/2,0,0),32)
        for x in (-0.48,-0.24,0,0.24,0.48):
            cylinder("M11 %s road roller"%side,(x,yc,0.145),0.098,track_w*0.58,M_WHEEL,tracks,(math.pi/2,0,0),32)
            cylinder("M11 %s roller hub"%side,(x,yc+sgn*track_w*0.30,0.145),0.034,0.016,M_DARK,tracks,(math.pi/2,0,0),24)
        # small independent simulated suspension struts
        for x in (-0.40,0,0.40):
            st=cylinder("M11 suspension damper",(x,yc+sgn*track_w*0.12,0.31),0.022,0.23,M_METAL,tracks,(0,math.radians(18),math.pi/2),16)
    # Lower armor hull with shortened/chamfered nose rather than a plain box.
    half_x=0.96; half_y=0.72; z0=0.46; z_top=body_h-0.16
    side_profile=[(-half_x,z0), (half_x,z0), (half_x,z_top-0.10),
                  (half_x-0.22,z_top),(-half_x+0.12,z_top),(-half_x,z_top-0.18)]
    verts=[]
    for y in (-half_y,half_y): verts.extend([(x,y,z) for x,z in side_profile])
    faces=[]; n=len(side_profile)
    faces.append(tuple(range(n)))
    faces.append(tuple(range(n,2*n)))
    for i in range(n): faces.append((i,(i+1)%n,(i+1)%n+n,i+n))
    mesh=bpy.data.meshes.new("M05 bevelled hull shell mesh")
    mesh.from_pydata(verts,[],faces); mesh.materials.append(M_BODY); mesh.update()
    obj=bpy.data.objects.new("M05 bevelled lower hull",mesh); hull.objects.link(obj)
    obj["module"]="M05 body shell"
    # Add thin bumper rails and side access panels.
    bumper_x=vehicle_l/2-0.04
    for x in (-bumper_x,bumper_x):
        cube("M10 impact bumper",(x,0,0.43),(0.08,1.36,0.10),M_DARK,chassis,0.03)
        for y in (-0.46,0.46):
            sphere("M10 recovery shackle",(x,y,0.47),(0.055,0.035,0.06),M_ORANGE,safety)
    for y in (-0.726,0.726):
        for x in (-0.48,0.22):
            cube("M05 service hatch",(x,y,0.76),(0.50,0.012,0.26),M_BODY,hull,0.02)
            for xoff in (-0.19,0.19):
                cylinder("M05 hatch fastener",(x+xoff,y*1.005,0.76),0.009,0.008,M_DARK,safety,(math.pi/2,0,0),12)
        # louver detail, deliberately sparse for viewport performance
        for i in range(6):
            cube("M05 vent louver",(0.52,y,0.71+i*0.035),(0.23,0.018,0.008),M_DARK,hull,0.002)
    # Roof sill frame makes the drone bay and doors visually legible.
    deck_z=z_top+0.012
    aperture_x=pad_l*0.5
    aperture_y=pad_w*0.5
    frame_y=0.70
    rail_z=deck_z+0.045
    for y in (-frame_y,frame_y):
        cube("M03 sliding door rail",(0,y,rail_z),(1.75,0.045,0.055),M_DARK,dock,0.015)
        cube("M03 rail metallic guide",(0,y,rail_z+0.031),(1.65,0.018,0.012),M_METAL,dock,0.004)
    for x in (-0.78,0.78):
        cube("M02 aperture end sill",(x,0,deck_z),(0.10,1.38,0.12),M_BODY,dock,0.018)
    # Landing platform sits inside the roof aperture.
    pad_z=deck_z+0.005
    cube("M04 1200mm landing platform",(0,0,pad_z),(pad_l*0.98,pad_w*0.98,0.025),M_PAD,dock,0.012)
    pad_top=pad_z+0.014
    ring=[(0.43*math.cos(2*math.pi*i/96),0.43*math.sin(2*math.pi*i/96),pad_top+0.002) for i in range(96)]
    curve_line("M04 H circle marking",ring,0.009,M_WHITE,dock,True)
    # H marking, four AprilTag-like simulation fiducials.
    for x in (-0.14,0.14): cube("M04 H marking",(x,0,pad_top+0.003),(0.075,0.45,0.005),M_WHITE,dock,0.004)
    cube("M04 H crossbar",(0,0,pad_top+0.003),(0.34,0.075,0.005),M_WHITE,dock,0.004)
    for x in (-0.48,0.48):
        for y in (-0.48,0.48):
            cube("M04 fiducial plate",(x,y,pad_top+0.006),(0.12,0.12,0.006),M_WHITE,dock,0.006)
            # high-contrast 3x3 marker mosaic
            for ix in (-1,0,1):
                for iy in (-1,0,1):
                    if (ix+iy)%2==0:
                        cube("M04 fiducial mark",(x+ix*0.025,y+iy*0.025,pad_top+0.010),(0.018,0.018,0.003),M_DARK,dock,0.001)
    # Two panels meet at centre. They slide longitudinally in opposite ways.
    doors=[]
    for side,sgn in (("front",1),("rear",-1)):
        door=cube("M02 %s sliding roof panel"%side,(sgn*0.335,0,rail_z+0.045),
                  (0.67,1.38,0.085),M_BODY,dock,0.03)
        door["module"]="M02 translating sliding cover"
        door["motion"]="linear X rail translation, no hinge rotation"
        # safety orange top grip and edge gasket
        handle=cube("M02 orange grab handle",(sgn*0.335,0,rail_z+0.095),(0.32,0.035,0.025),M_ORANGE,dock,0.012)
        gasket=cube("M02 door gasket",(sgn*0.335,0,rail_z+0.002),(0.65,1.40,0.009),M_DARK,dock,0.015)
        # Keep the handle and gasket attached to the translating door panel.
        for child in (handle,gasket):
            child.parent=door
            child.matrix_parent_inverse=door.matrix_world.inverted()
        for frame,shift in ((1,0),(24,0),(48,sgn*0.72),(96,sgn*0.72),(120,0)):
            door.location.x=sgn*0.335+shift
            door.keyframe_insert(data_path="location",frame=frame,group="simulated translating roof")
        doors.append(door)
    scene.frame_set(48)
    # Simulation cameras: vehicle forward view and landing-area mast view.
    pod1=cube("Simulated vehicle front camera housing",(1.0,0,0.78),(0.18,0.22,0.12),M_DARK,safety,0.025)
    sphere("Simulated vehicle front RGB lens",(1.10,0,0.78),(0.035,0.07,0.045),M_LENS,safety)
    pod1["simulation_only"]=True
    cylinder("Landing pad overview mast",(-0.63,0.48,1.20),0.035,0.34,M_DARK,safety)
    sphere("Landing pad simulation camera",(-0.63,0.48,1.39),(0.08,0.065,0.055),M_DARK,safety)
    sphere("Landing pad camera lens",(-0.58,0.48,1.39),(0.025,0.04,0.032),M_LENS,safety)
    add_text("Side model label","KUBUSH-PV-01",(0.05,-0.735,0.67),0.075,M_DARK,safety)
    add_text("Simulation-only label","SIMULATION MODEL",(0.0,-0.735,0.59),0.036,M_ORANGE,safety)
    build_uav(pad_top,dock)
    # Ground mat and studio staging.
    stage=collection("Presentation stage")
    cube("Neutral ground plane",(0,0,-0.035),(7,6,0.07),M_GROUND,stage,0.08)
    # Lighting and camera.
    bpy.ops.object.camera_add(location=(3.65,-5.45,3.75))
    cam=bpy.context.object; cam.name="Render camera - open mobile nest"
    direction=Vector((0,0,0.78))-cam.location
    cam.rotation_euler=direction.to_track_quat("-Z","Y").to_euler()
    # Keep the flying simulation UAV and the complete tracked chassis in frame.
    cam.data.type="ORTHO"; cam.data.ortho_scale=4.55
    scene.camera=cam; move_to(cam,stage)
    def area(name,loc,power,size,color):
        bpy.ops.object.light_add(type="AREA",location=loc)
        o=bpy.context.object; o.name=name; o.data.energy=power; o.data.shape="DISK"; o.data.size=size; o.data.color=color
        o.rotation_euler=(Vector((0,0,0.5))-o.location).to_track_quat("-Z","Y").to_euler(); move_to(o,stage)
    area("Key softbox",(1.5,-2.5,4.2),520,3.5,(1.0,0.90,0.76))
    area("Fill softbox",(-2.5,-1.0,2.5),340,3.0,(0.72,0.84,1.0))
    area("Rear rim light",(0.5,2.8,3.2),600,2.8,(1.0,0.58,0.30))
    scene.render.filepath=str(OUT_RENDER)
    # Mark key groups and their data provenance for downstream simulation use.
    for obj in bpy.data.objects:
        if obj.name.startswith(("Simulated", "Landing pad simulation", "M01")):
            obj["simulation_only"]=True
    return scene,doors


def main():
    dims=read_dimensions(DIMS_PATH)
    for path in (OUT_BLEND.parent,OUT_GLB.parent,OUT_RENDER.parent,OUT_MANIFEST.parent): path.mkdir(parents=True,exist_ok=True)
    scene,doors=build_model(dims)
    # Save editable source at an open-door hero frame and export the visual mesh.
    scene.frame_set(48)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND))
    bpy.ops.export_scene.gltf(filepath=str(OUT_GLB),export_format="GLB",export_animations=True,
                              export_apply=True,export_cameras=False,export_lights=False)
    scene.render.filepath=str(OUT_RENDER)
    bpy.ops.render.render(write_still=True)
    manifest={"model":"KUBUSH-PV-01_stageC","blender_version":bpy.app.version_string,
        "source_dimensions":"configs/dimensions.yaml","units":"metric metres",
        "reference_source":"three Gemini concept images supplied in automonous vechie",
        "outputs":{"blend":str(OUT_BLEND),"glb":str(OUT_GLB),"preview_png":str(OUT_RENDER)},
        "features":["hollow continuous track belts with visible roller train and tread shoes",
                    "bevelled concept hull with service hatches and vents",
                    "two independently animated longitudinal sliding roof covers",
                    "marked 1200 mm landing pad and AprilTag-style simulated markers",
                    "simulation UAV with quad rotors and dual sensor gimbal",
                    "simulated front and pad overview camera housings"],
        "animation":{"frame_start":1,"frame_open":48,"frame_hold_end":96,"frame_closed":120,
                     "sequence":"covers open, simulated UAV lifts, hovers, and lands before covers close"},
        "assumptions":{"ground_clearance_mm":dims["ground_clearance_mm"]*1000,
                       "door_opening_travel_mm":720,"track_end_radius_mm":220,
                       "camera_housings_are_simulated":True,"not_manufacturing_geometry":True}}
    OUT_MANIFEST.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(manifest,ensure_ascii=False))


if __name__=="__main__":
    main()
