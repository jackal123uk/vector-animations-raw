"""
build_vector_rig.py — Create the VectorRig Blender armature from scratch.

Usage
-----
    blender --background --python build_vector_rig.py
    blender --background --python build_vector_rig.py -- --output /abs/path/vector_rig.blend

What it creates
---------------
* Scene with metric mm units  (1 Blender Unit = 1 mm)
* Armature object "VectorRig" with 24 pose-control bones
* Custom properties on each pose bone:
    moac_ctrl       → Radius (int)
    backpack_ctrl   → 20 RGBA light channels (float 0–1)
    event_ctrl      → event_trigger (int)
    face_ctrl       → 6 face-level ProceduralFaceKeyFrame params (float)
    mech_eye_L_ctrl → 25 LeftEye params  (float; defaults = Maya resting values)
    mech_eye_R_ctrl → 25 RightEye params (float; defaults = Maya resting values)
* Proxy mesh objects (body, head, two wheels, lift arm) for visual context
* Camera "face_cam" – orthographic, aimed at face screen, render res 184×96
* Saves to  assets/tools/blender/rig/vector_rig.blend  (or --output path)

Coordinate convention
---------------------
    X  = right (character's right, viewer's left)
    Y  = depth (negative Y = front of robot, facing viewer)
    Z  = up
All dimensions in mm (1 Blender Unit = 1 mm after unit_scale).

Bone overview (24 bones)
-------------------------
Movement (7):
    moac_ctrl, wheel_L_ctrl, wheel_R_ctrl, lift_ctrl,
    mech_head_ctrl, backpack_ctrl, event_ctrl

Face / eye (17):
    face_ctrl,
    mech_eye_L_ctrl, mech_eye_R_ctrl,
    mech_L_pupil_ctrl, mech_R_pupil_ctrl,
    mech_upperLid_L_ctrl, mech_upperLid_R_ctrl,
    mech_lwrLid_L_ctrl, mech_lwrLid_R_ctrl,
    eyeCorner_L_Inner_Lower, eyeCorner_L_Inner_Upper,
    eyeCorner_L_Outer_Upper, eyeCorner_L_Outer_Lower,
    eyeCorner_R_Inner_Lower, eyeCorner_R_Inner_Upper,
    eyeCorner_R_Outer_Upper, eyeCorner_R_Outer_Lower
"""

import bpy
import mathutils
import math
import os
import sys
import argparse


# ── Output path ────────────────────────────────────────────────────────────────
_SCRIPT_DIR  = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OUT  = os.path.normpath(
    os.path.join(_SCRIPT_DIR, "..", "rig", "vector_rig.blend"))

# ── Geometry source ────────────────────────────────────────────────────────────
# OBJ is used in preference to FBX: the rig FBX contains Maya skin-cluster data
# that crashes Blender 4.x's FBX importer (KeyError: jnt_grp).  The OBJ is
# pure geometry — no skeleton — and imports cleanly.
# Low-res version (~13 MB) keeps the .blend manageable.
# Swap the filename to Victor_rig_01.obj for full-resolution geometry.
_GEO_OBJ = os.path.normpath(os.path.join(
    _SCRIPT_DIR, "..", "..", "..", "rigs", "Base", "obj",
    "Victor_rig_01_low_res_test.obj"))
# Expected height of the robot mesh after correct unit conversion (mm)
_ROBOT_HEIGHT_MM = 82.0


# ── Robot dimensions (mm) ──────────────────────────────────────────────────────
BODY_W  = 60.0    # body width  (X)
BODY_D  = 40.0    # body depth  (Y)
BODY_H  = 55.0    # body height (Z)

HEAD_W  = 45.0    # head width  (measured: X ±22.5 → 45 mm)
HEAD_D  = 64.0    # head depth  (measured: Y −32→+32 in Z 55–65 slab)
HEAD_H  = 17.0    # head height to face-screen centre  (Z 55→72)
HEAD_Z  = 58.0    # head bottom Z (LP_Top mesh Z-min from bounding box: 58 mm)

WHEEL_R = 13.2    # wheel radius (measured: LP_L_Whee Z-centre = 13.2 mm)
WHEEL_T =  8.0    # wheel thickness (X extent / 2)
WHEEL_X = 24.0    # wheel axle X offset (measured: LP_L_Whee X-centre = 23.7 mm)
# NOTE: in the OBJ file "L" = character's left = +X, "R" = character's right = -X.
# wheel_L_ctrl bone is at +WHEEL_X, wheel_R_ctrl bone is at -WHEEL_X.
# Wheel bone sits at the FRONT DRIVE SPROCKET (LP_Large_), not the track mid-point.
# LP_Large_ bounding-box centre: (±24.1, −25.0, 13.8) — measured by diagnostic script.
WHEEL_FRONT_Y = -25.0   # Y of front drive sprocket (LP_Large_ Y-centre)
WHEEL_FRONT_Z =  13.5   # Z of front drive sprocket (LP_Large_ Z-centre)

# ── Lift arm geometry (measured from LP_Arms_GRP meshes) ───────────────────────
# The arm members run from the front fork (Y ≈ −50 mm) to the body attachment.
# The pivot (body attachment) is at the rear of the body at Y ≈ +20 mm, Z ≈ 28 mm.
LIFT_PIVOT_Y =  20.0   # Y of arm pivot (rear body mount, +Y = back of robot)
LIFT_PIVOT_Z =  28.0   # Z of arm pivot (height above ground)

# ── Mechanical angle limits (from robot_config / export_for_robot) ─────────────
HEAD_ANGLE_MIN_DEG = -22.0   # head looking down  (MIN_HEAD_ANGLE_DEG)
HEAD_ANGLE_MAX_DEG = +45.0   # head looking up    (MAX_HEAD_ANGLE_DEG)
LIFT_ANGLE_MIN_DEG =   0.0   # lift lowered (arm at 32 mm)  LIFT_ANGLE_MIN_RIG_DEG
LIFT_ANGLE_MAX_DEG = -55.5   # lift raised  (arm at 92 mm)  LIFT_ANGLE_MAX_RIG_DEG

# Face screen dimensions (measured from mesh slab Z 65–72):
#   X ±15.8 → 31.6 mm wide, Y front at −24.4 mm, Z centre ≈ 68.5 mm
FACE_SCREEN_W = 32.0   # display width in mm  (≈ 184 px at 172 dpi)
FACE_Z  = HEAD_Z + HEAD_H * 0.5   # ≈ 63.5 mm  (head-centre Z)
FACE_Y  = -24.0                    # front surface of face screen (measured)


# ── Bone definitions ───────────────────────────────────────────────────────────
# (name,  head_xyz,  tail_xyz,  parent_or_None)
_EY = FACE_Y - 2   # eye bone front-face offset
BONE_DEFS = [
    # ── Major controllers (unparented for independent world-space export) ──────
    ("moac_ctrl",          (0,  0,  0),         (0,  0,  20),         None),
    # All mechanical sub-controls are children of moac_ctrl so that body
    # translation / rotation (driven by moac_ctrl) carries everything with it.
    # OBJ convention: "L" = character's left = +X side; bones sit at front drive sprocket.
    ("wheel_L_ctrl",       (+WHEEL_X, WHEEL_FRONT_Y, WHEEL_FRONT_Z),
                           (+WHEEL_X, WHEEL_FRONT_Y, WHEEL_FRONT_Z+10), "moac_ctrl"),
    ("wheel_R_ctrl",       (-WHEEL_X, WHEEL_FRONT_Y, WHEEL_FRONT_Z),
                           (-WHEEL_X, WHEEL_FRONT_Y, WHEEL_FRONT_Z+10), "moac_ctrl"),
    # Lift: pivot at rear-body arm attachment (Y=+LIFT_PIVOT_Y), pointing straight up
    # so that local-X = world-X = the arm shaft axis (rotation.X lifts the arm).
    ("lift_ctrl",          (0, LIFT_PIVOT_Y, LIFT_PIVOT_Z),
                           (0, LIFT_PIVOT_Y, LIFT_PIVOT_Z + 22), "moac_ctrl"),
    ("mech_head_ctrl",     (0,  0,  HEAD_Z),   (0,  0,  HEAD_Z+HEAD_H), "moac_ctrl"),
    ("backpack_ctrl",      (0,  BODY_D/2, 30), (0,  BODY_D/2, 50), "moac_ctrl"),
    ("event_ctrl",         (0,  0,  HEAD_Z+HEAD_H+4),
                           (0,  0,  HEAD_Z+HEAD_H+14), "moac_ctrl"),

    # ── Face bones (parented to mech_head_ctrl) ────────────────────────────────
    ("face_ctrl",          (0,   FACE_Y, FACE_Z),
                           (0,   FACE_Y, FACE_Z+8), "mech_head_ctrl"),

    # ── Eye bones (parented to face_ctrl) ─────────────────────────────────────
    ("mech_eye_L_ctrl",    ( 13, _EY, FACE_Z),    ( 13, _EY, FACE_Z+6),  "face_ctrl"),
    ("mech_eye_R_ctrl",    (-13, _EY, FACE_Z),    (-13, _EY, FACE_Z+6),  "face_ctrl"),

    # ── Pupil bones (parented to respective eye ctrl) ─────────────────────────
    ("mech_L_pupil_ctrl",  ( 13, _EY-3, FACE_Z+2), ( 13, _EY-3, FACE_Z+5),
                           "mech_eye_L_ctrl"),
    ("mech_R_pupil_ctrl",  (-13, _EY-3, FACE_Z+2), (-13, _EY-3, FACE_Z+5),
                           "mech_eye_R_ctrl"),

    # ── Lid bones (parented to respective eye ctrl) ────────────────────────────
    ("mech_upperLid_L_ctrl", ( 13, _EY, FACE_Z+6),  ( 13, _EY, FACE_Z+9),
                              "mech_eye_L_ctrl"),
    ("mech_upperLid_R_ctrl", (-13, _EY, FACE_Z+6),  (-13, _EY, FACE_Z+9),
                              "mech_eye_R_ctrl"),
    ("mech_lwrLid_L_ctrl",   ( 13, _EY, FACE_Z-3),  ( 13, _EY, FACE_Z),
                              "mech_eye_L_ctrl"),
    ("mech_lwrLid_R_ctrl",   (-13, _EY, FACE_Z-3),  (-13, _EY, FACE_Z),
                              "mech_eye_R_ctrl"),

    # ── Eye corner bones (parented to respective eye ctrl) ────────────────────
    ("eyeCorner_L_Inner_Lower", ( 8, _EY, FACE_Z-3),  ( 8, _EY-3, FACE_Z-3),
                                "mech_eye_L_ctrl"),
    ("eyeCorner_L_Inner_Upper", ( 8, _EY, FACE_Z+6),  ( 8, _EY-3, FACE_Z+6),
                                "mech_eye_L_ctrl"),
    ("eyeCorner_L_Outer_Upper", (18, _EY, FACE_Z+6),  (18, _EY-3, FACE_Z+6),
                                "mech_eye_L_ctrl"),
    ("eyeCorner_L_Outer_Lower", (18, _EY, FACE_Z-3),  (18, _EY-3, FACE_Z-3),
                                "mech_eye_L_ctrl"),
    ("eyeCorner_R_Inner_Lower", (-8, _EY, FACE_Z-3),  (-8, _EY-3, FACE_Z-3),
                                "mech_eye_R_ctrl"),
    ("eyeCorner_R_Inner_Upper", (-8, _EY, FACE_Z+6),  (-8, _EY-3, FACE_Z+6),
                                "mech_eye_R_ctrl"),
    ("eyeCorner_R_Outer_Upper", (-18, _EY, FACE_Z+6), (-18, _EY-3, FACE_Z+6),
                                "mech_eye_R_ctrl"),
    ("eyeCorner_R_Outer_Lower", (-18, _EY, FACE_Z-3), (-18, _EY-3, FACE_Z-3),
                                "mech_eye_R_ctrl"),
]


# ── Custom properties: (prop_name, default_value, min, max, description) ──────

MOAC_PROPS = [
    ("Radius", 0, -32768, 32767,
     "Arc radius in mm (0=straight, negative=left, positive=right; "
     "matches BodyMotionKeyFrame radius_mm)"),
]

BACKPACK_LIGHT_PROPS = []
for _zone in ("Back", "Front", "Middle", "Left", "Right"):
    for _ch, _desc in (("R", "red"), ("G", "green"), ("B", "blue"), ("A", "brightness")):
        BACKPACK_LIGHT_PROPS.append(
            ("%s_%s" % (_zone, _ch), 0.0, 0.0, 1.0,
             "BackpackLights %s %s (0–1)" % (_zone, _desc)))

EVENT_PROPS = [
    ("event_trigger", 0, 0, 9999,
     "EventKeyFrame event_id (0 = no event; match Wwise/robot event IDs)"),
]

FACE_CTRL_PROPS = [
    ("FaceCenterX",    0.0,  -184.0, 184.0,  "Procedural face center X (pixels)"),
    ("FaceCenterY",    0.0,   -96.0,  96.0,  "Procedural face center Y (pixels)"),
    ("FaceScaleX",     1.0,    0.0,   10.0,  "Procedural face scale X"),
    ("FaceScaleY",     1.0,    0.0,   10.0,  "Procedural face scale Y"),
    ("FaceAngle",      0.0, -180.0,  180.0,  "Procedural face angle (degrees)"),
    ("ScanlineOpacity",1.0,    0.0,    1.0,  "Face scanline opacity (0–1)"),
]

# LeftEye params on mech_eye_L_ctrl  (maps to rightEye array in JSON)
EYE_L_PROPS = [
    ("LeftEyeCenterX",            -7.316, -184.0, 184.0, "LeftEye center X (pixels); → rightEye[0] in JSON"),
    ("LeftEyeCenterY",             0.0,   -96.0,  96.0,  "LeftEye center Y (pixels); → rightEye[1]"),
    ("LeftEyeScaleX",              1.517,  0.0,   10.0,  "LeftEye scale X; → rightEye[2]"),
    ("LeftEyeScaleY",              1.145,  0.0,   10.0,  "LeftEye scale Y; → rightEye[3]"),
    ("LeftEyeAngle",               0.0, -180.0,  180.0,  "LeftEye angle (degrees); → rightEye[4]"),
    ("Eye_Corner_L_Inner_Lower_X", 0.6,    0.0,    1.0,  "Eye corner L inner-lower X; → rightEye[5]"),
    ("Eye_Corner_L_Inner_Lower_Y", 0.6,    0.0,    1.0,  "Eye corner L inner-lower Y; → rightEye[6]"),
    ("Eye_Corner_L_Inner_Upper_X", 0.6,    0.0,    1.0,  "Eye corner L inner-upper X; → rightEye[7]"),
    ("Eye_Corner_L_Inner_Upper_Y", 0.6,    0.0,    1.0,  "Eye corner L inner-upper Y; → rightEye[8]"),
    ("Eye_Corner_L_Outer_Upper_X", 0.6,    0.0,    1.0,  "Eye corner L outer-upper X; → rightEye[9]"),
    ("Eye_Corner_L_Outer_Upper_Y", 0.6,    0.0,    1.0,  "Eye corner L outer-upper Y; → rightEye[10]"),
    ("Eye_Corner_L_Outer_Lower_X", 0.6,    0.0,    1.0,  "Eye corner L outer-lower X; → rightEye[11]"),
    ("Eye_Corner_L_Outer_Lower_Y", 0.6,    0.0,    1.0,  "Eye corner L outer-lower Y; → rightEye[12]"),
    ("LeftEyeUpperLidY",           0.0,   -1.0,    1.0,  "LeftEye upper lid Y; → rightEye[13]"),
    ("LeftEyeUpperLidAngle",       0.0, -180.0,  180.0,  "LeftEye upper lid angle; → rightEye[14]"),
    ("Left_Eye_Upper_Lid_Bend",    0.0,   -1.0,    1.0,  "LeftEye upper lid bend; → rightEye[15]"),
    ("LeftEyeLowerLidY",           0.0,   -1.0,    1.0,  "LeftEye lower lid Y; → rightEye[16]"),
    ("LeftEyeLowerLidAngle",       0.0, -180.0,  180.0,  "LeftEye lower lid angle; → rightEye[17]"),
    ("Left_Eye_Lower_Lid_Bend",    0.0,   -1.0,    1.0,  "LeftEye lower lid bend; → rightEye[18]"),
    ("LeftEyeSaturation",          1.0,    0.0,    2.0,  "LeftEye saturation; → rightEye[19]"),
    ("LeftEyeLightness",           1.0,    0.0,    2.0,  "LeftEye lightness; → rightEye[20]"),
    ("LeftEyeGlowSize",            0.0,    0.0,   10.0,  "LeftEye glow size; → rightEye[21]"),
    ("LeftHotSpotCenterX",         0.0, -184.0,  184.0,  "LeftEye hotspot center X; → rightEye[22]"),
    ("LeftHotSpotCenterY",         0.0,  -96.0,   96.0,  "LeftEye hotspot center Y; → rightEye[23]"),
    ("LeftGlowLightness",          0.0,    0.0,    2.0,  "LeftEye glow lightness; → rightEye[24]"),
]

# RightEye params on mech_eye_R_ctrl  (maps to leftEye array in JSON)
EYE_R_PROPS = [
    ("RightEyeCenterX",             8.107, -184.0, 184.0, "RightEye center X; → leftEye[0]"),
    ("RightEyeCenterY",             0.0,   -96.0,  96.0,  "RightEye center Y; → leftEye[1]"),
    ("RightEyeScaleX",              1.517,  0.0,   10.0,  "RightEye scale X; → leftEye[2]"),
    ("RightEyeScaleY",              1.145,  0.0,   10.0,  "RightEye scale Y; → leftEye[3]"),
    ("RightEyeAngle",               0.0, -180.0,  180.0,  "RightEye angle; → leftEye[4]"),
    ("Eye_Corner_R_Inner_Lower_X",  0.6,    0.0,    1.0,  "Eye corner R inner-lower X; → leftEye[5]"),
    ("Eye_Corner_R_Inner_Lower_Y",  0.6,    0.0,    1.0,  "Eye corner R inner-lower Y; → leftEye[6]"),
    ("Eye_Corner_R_Inner_Upper_X",  0.6,    0.0,    1.0,  "Eye corner R inner-upper X; → leftEye[7]"),
    ("Eye_Corner_R_Inner_Upper_Y",  0.6,    0.0,    1.0,  "Eye corner R inner-upper Y; → leftEye[8]"),
    ("Eye_Corner_R_Outer_Upper_X",  0.6,    0.0,    1.0,  "Eye corner R outer-upper X; → leftEye[9]"),
    ("Eye_Corner_R_Outer_Upper_Y",  0.6,    0.0,    1.0,  "Eye corner R outer-upper Y; → leftEye[10]"),
    ("Eye_Corner_R_Outer_Lower_X",  0.6,    0.0,    1.0,  "Eye corner R outer-lower X; → leftEye[11]"),
    ("Eye_Corner_R_Outer_Lower_Y",  0.6,    0.0,    1.0,  "Eye corner R outer-lower Y; → leftEye[12]"),
    ("RightEyeUpperLidY",           0.0,   -1.0,    1.0,  "RightEye upper lid Y; → leftEye[13]"),
    ("RightEyeUpperLidAngle",       0.0, -180.0,  180.0,  "RightEye upper lid angle; → leftEye[14]"),
    ("Right_Eye_Upper_Lid_Bend",    0.0,   -1.0,    1.0,  "RightEye upper lid bend; → leftEye[15]"),
    ("RightEyeLowerLidY",           0.0,   -1.0,    1.0,  "RightEye lower lid Y; → leftEye[16]"),
    ("RightEyeLowerLidAngle",       0.0, -180.0,  180.0,  "RightEye lower lid angle; → leftEye[17]"),
    ("Right_Eye_Lower_Lid_Bend",    0.0,   -1.0,    1.0,  "RightEye lower lid bend; → leftEye[18]"),
    ("RightEyeSaturation",          1.0,    0.0,    2.0,  "RightEye saturation; → leftEye[19]"),
    ("RightEyeLightness",           1.0,    0.0,    2.0,  "RightEye lightness; → leftEye[20]"),
    ("RightEyeGlowSize",            0.0,    0.0,   10.0,  "RightEye glow size; → leftEye[21]"),
    ("RightHotSpotCenterX",         0.0, -184.0,  184.0,  "RightEye hotspot center X; → leftEye[22]"),
    ("RightHotSpotCenterY",         0.0,  -96.0,   96.0,  "RightEye hotspot center Y; → leftEye[23]"),
    ("RightGlowLightness",          0.0,    0.0,    2.0,  "RightEye glow lightness; → leftEye[24]"),
]

BONE_CUSTOM_PROPS = {
    "moac_ctrl":       MOAC_PROPS,
    "backpack_ctrl":   BACKPACK_LIGHT_PROPS,
    "event_ctrl":      EVENT_PROPS,
    "face_ctrl":       FACE_CTRL_PROPS,
    "mech_eye_L_ctrl": EYE_L_PROPS,
    "mech_eye_R_ctrl": EYE_R_PROPS,
}

assert len(EYE_L_PROPS) == 25, "Expected 25 LeftEye params"
assert len(EYE_R_PROPS) == 25, "Expected 25 RightEye params"
assert len(BACKPACK_LIGHT_PROPS) == 20, "Expected 20 backpack light props"


# ── Helpers ────────────────────────────────────────────────────────────────────

def parse_args():
    """Parse optional --output argument after the '--' separator."""
    argv = sys.argv
    try:
        sep = argv.index("--") + 1
    except ValueError:
        sep = len(argv)
    parser = argparse.ArgumentParser(
        description="Build the VectorRig Blender file.")
    parser.add_argument("--output", "-o", default=DEFAULT_OUT,
                        help="Output .blend path (default: %s)" % DEFAULT_OUT)
    return parser.parse_args(argv[sep:])


def clear_scene():
    """Delete all default objects (cube, light, camera)."""
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=True)
    # Purge orphan data
    for block_type in (bpy.data.meshes, bpy.data.lights,
                       bpy.data.cameras, bpy.data.armatures):
        for block in list(block_type):
            if block.users == 0:
                block_type.remove(block)


def set_scene_units(scene):
    """Configure metric mm units (1 Blender Unit = 1 mm)."""
    scene.unit_settings.system       = "METRIC"
    scene.unit_settings.scale_length = 0.001   # 1 BU = 1 mm
    scene.unit_settings.length_unit  = "MILLIMETERS"


def set_scene_fps(scene, fps=30):
    scene.render.fps     = fps
    scene.render.fps_base = 1.0
    scene.frame_start    = 1
    scene.frame_end      = 30


# ── Armature ───────────────────────────────────────────────────────────────────

def create_armature(scene, collection):
    """Create the VectorRig armature object and enter Edit Mode."""
    arm_data = bpy.data.armatures.new("VectorRig")
    arm_obj  = bpy.data.objects.new("VectorRig", arm_data)
    collection.objects.link(arm_obj)

    # Make it active and select it
    bpy.context.view_layer.objects.active = arm_obj
    arm_obj.select_set(True)
    arm_data.display_type = "OCTAHEDRAL"
    arm_data.show_names   = True
    arm_obj.show_in_front = True    # bones always draw over mesh geometry
    return arm_obj, arm_data


def add_bones(arm_obj):
    """
    Enter Edit Mode, create all bones with correct heads/tails and parent
    relationships, then return to Object Mode.
    """
    bpy.ops.object.mode_set(mode="EDIT")
    ebs = arm_obj.data.edit_bones

    created = {}

    # First pass: create all bones
    for name, head, tail, _parent in BONE_DEFS:
        eb        = ebs.new(name)
        eb.head   = mathutils.Vector(head)
        eb.tail   = mathutils.Vector(tail)
        eb.use_deform = False   # control rig — no skinning
        created[name] = eb

    # Second pass: assign parents (must happen after all bones are created)
    for name, _head, _tail, parent_name in BONE_DEFS:
        if parent_name is not None:
            created[name].parent       = created[parent_name]
            created[name].use_connect  = False   # disconnected (floating) parent

    bpy.ops.object.mode_set(mode="OBJECT")
    print("[VectorRig] Created %d bones." % len(BONE_DEFS))


def _set_custom_prop(pose_bone, name, default, mn, mx, description):
    """
    Assign a custom property on a pose bone with min/max/description UI data.
    Works with Blender 3.6 and 4.x.
    """
    # Determine type from default value
    if isinstance(default, int):
        pose_bone[name] = int(default)
    else:
        pose_bone[name] = float(default)

    try:
        ui = pose_bone.id_properties_ui(name)
        ui.update(
            min=mn, max=mx, soft_min=mn, soft_max=mx,
            description=description,
            default=default,
        )
    except Exception as exc:
        # id_properties_ui was added in Blender 3.0; warn and skip if unavailable
        print("[VectorRig] Warning: could not set UI data for '%s': %s" % (name, exc))


def apply_custom_properties(arm_obj):
    """Add all custom properties to pose bones."""
    for bone_name, props in BONE_CUSTOM_PROPS.items():
        if bone_name not in arm_obj.pose.bones:
            print("[VectorRig] Warning: bone '%s' not found — skipping props." % bone_name)
            continue
        pb = arm_obj.pose.bones[bone_name]
        for (prop_name, default, mn, mx, desc) in props:
            _set_custom_prop(pb, prop_name, default, mn, mx, desc)
    print("[VectorRig] Custom properties applied.")


# ── Bone display colours ───────────────────────────────────────────────────────

# Blender 4.0+ uses bone.color.palette instead of bone groups.
# We apply colour where the API is available, otherwise silently skip.

_BONE_COLOURS = {
    # bone_name: palette string (Blender 4.x naming)
    "moac_ctrl":     "THEME01",   # red
    "wheel_L_ctrl":  "THEME01",
    "wheel_R_ctrl":  "THEME01",
    "lift_ctrl":     "THEME04",   # blue-green
    "mech_head_ctrl":"THEME02",   # orange
    "backpack_ctrl": "THEME06",   # magenta
    "event_ctrl":    "THEME07",   # bone/beige
    "face_ctrl":     "THEME03",   # yellow
    "mech_eye_L_ctrl": "THEME03",
    "mech_eye_R_ctrl": "THEME03",
}


def apply_bone_colours(arm_obj):
    """Set bone display colours (Blender 4.x only; silently skipped on 3.x)."""
    for bone_name, palette in _BONE_COLOURS.items():
        if bone_name not in arm_obj.pose.bones:
            continue
        pb = arm_obj.pose.bones[bone_name]
        try:
            pb.color.palette = palette
        except AttributeError:
            return   # Blender 3.x — bone.color.palette doesn't exist yet
    print("[VectorRig] Bone colours applied (Blender 4.x).")


# ── Proxy geometry ─────────────────────────────────────────────────────────────

def _add_box(name, location, dimensions, collection):
    """Create a box mesh centred at `location` with given dimensions (mm)."""
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0))
    obj = bpy.context.active_object
    obj.name = "%s_proxy" % name
    # Scale to target dimensions (cube has size=1 → extend ±0.5 on each axis)
    obj.scale = (dimensions[0] / 2.0,
                 dimensions[1] / 2.0,
                 dimensions[2] / 2.0)
    obj.location = location
    # Move from default collection to target collection
    for coll in list(obj.users_collection):
        coll.objects.unlink(obj)
    collection.objects.link(obj)
    return obj


def _add_cylinder(name, location, radius, depth, axis, collection):
    """Create a cylinder (e.g. a wheel)."""
    bpy.ops.mesh.primitive_cylinder_add(
        radius=radius, depth=depth,
        location=(0, 0, 0))
    obj = bpy.context.active_object
    obj.name = "%s_proxy" % name
    # Rotate so depth is along the requested axis
    if axis == "X":
        obj.rotation_euler = (0, math.radians(90), 0)
    elif axis == "Y":
        obj.rotation_euler = (math.radians(90), 0, 0)
    # Default cylinder depth is along Z
    obj.location = location
    for coll in list(obj.users_collection):
        coll.objects.unlink(obj)
    collection.objects.link(obj)
    return obj


# ── OBJ group → bone mapping ────────────────────────────────────────────────────
# Blender names OBJ groups by concatenating the 'g' tokens from the OBJ file.
# These rules match substrings of the lowercased object name.
# Order matters: more-specific keywords must come before generic ones.
_OBJ_BONE_RULES = [
    # ── Eyelids (must come before generic "eye" to avoid mis-matching) ──────────
    # OBJ groups: eyeLid_L_bttm_geo, eyeLid_L_top_geo, eyeLid_R_bttm_geo, …
    ("eyelid_l_bttm",    "mech_lwrLid_L_ctrl"),
    ("eyelid_l_top",     "mech_upperLid_L_ctrl"),
    ("eyelid_r_bttm",    "mech_lwrLid_R_ctrl"),
    ("eyelid_r_top",     "mech_upperLid_R_ctrl"),
    # ── Eye balls / pupils ──────────────────────────────────────────────────────
    ("eye_l_geo",        "mech_eye_L_ctrl"),
    ("eye_r_geo",        "mech_eye_R_ctrl"),
    ("pupil_l",          "mech_L_pupil_ctrl"),
    ("pupil_r",          "mech_R_pupil_ctrl"),
    ("upperlid_l",       "mech_upperLid_L_ctrl"),
    ("upperlid_r",       "mech_upperLid_R_ctrl"),
    ("lwrlid_l",         "mech_lwrLid_L_ctrl"),
    ("lwrlid_r",         "mech_lwrLid_R_ctrl"),
    # ── Backpack screen (back of robot) ─────────────────────────────────────────
    ("backscreen",       "backpack_ctrl"),
    ("back_screen",      "backpack_ctrl"),
    # ── Face screen bezel and overscan render plane ───────────────────────────────
    # These are Eye_rig_geo_grp sub-meshes that must follow the face screen.
    ("screenedge",       "face_ctrl"),
    ("overscan",         "face_ctrl"),
    # ── Head / face sub-parts ────────────────────────────────────────────────────
    ("lp_face",          "face_ctrl"),
    ("lp_top",           "mech_head_ctrl"),
    ("lp_head",          "mech_head_ctrl"),
    ("lp_sides",         "mech_head_ctrl"),   # head-housing side panels
    # ── Lift arm parallelogram linkage ───────────────────────────────────────────
    # OBJ "L" = character's left = +X side; both sides share lift_ctrl pivot.
    ("lp_l_lower_hand",  "lift_ctrl"),
    ("lp_r_lower_hand",  "lift_ctrl"),
    ("lp_l_upper_hand",  "lift_ctrl"),
    ("lp_r_upper_hand",  "lift_ctrl"),
    ("lp_l_lower",       "lift_ctrl"),
    ("lp_arms",          "lift_ctrl"),
    ("lp_arm",           "lift_ctrl"),
    ("lp_hand",          "lift_ctrl"),
    # ── Wheels: only the front DRIVE SPROCKET (LP_Large_) spins with wheel_ctrl ──
    # LP_L_Whee / LP_R_Whe are the outer track housings → they stay with the body.
    # LP_Large_ naming: right side assemblies got "side1" suffix from Blender's
    # name-collision rename of "LP_L_Side" → "LP_L_Side.001" → stored as "LP_L_Side1".
    (("lp_large", "side1"), "wheel_R_ctrl"),   # right front drive sprocket
    ("lp_large",            "wheel_L_ctrl"),   # left front drive sprocket (no "side1")
    # ── Body chassis (includes track housings LP_L_Whee/LP_R_Whe, treads, idlers) ─
    ("lp_body",          "moac_ctrl"),
    ("lp_pcube",         "moac_ctrl"),
]


def _bone_for_obj(obj_name):
    """
    Return the control bone name that best matches an OBJ group mesh object.

    Blender names split-group objects after the space-separated OBJ 'g' tokens
    (e.g. "geo_grp actor_grp LP_Head_GRP low_res_grp LP_Face").  We match the
    first keyword found in the lowercased name.  Falls back to 'moac_ctrl'
    (the body) for any object that does not match a more specific rule.

    Rule keys can be:
      str   — simple substring match (any single keyword present in name)
      tuple — AND match (ALL keywords must be present in name); useful to
              disambiguate objects that share one token but differ by another
              (e.g. LP_Large_ left vs right side).
    """
    n = obj_name.lower()
    for keyword, bone in _OBJ_BONE_RULES:
        if isinstance(keyword, tuple):
            if all(k in n for k in keyword):
                return bone
        else:
            if keyword in n:
                return bone
    return "moac_ctrl"   # default: parent to main body controller


def _parent_to_bone(obj, arm_obj, bone_name):
    """
    Parent *obj* to *bone_name* inside *arm_obj*, preserving the object's
    current world-space position.

    Uses BONE parenting so the mesh piece follows that specific bone when
    the rig is posed, giving instant visual feedback in the viewport.
    """
    pb = arm_obj.pose.bones.get(bone_name)
    if pb is None:
        print("[VectorRig]   Warning: bone %r not found, skipping." % bone_name)
        return

    # Save current world matrix BEFORE reparenting (Blender will change it)
    mat_world = obj.matrix_world.copy()

    obj.parent      = arm_obj
    obj.parent_type = "BONE"
    obj.parent_bone = bone_name

    # Force the dependency graph to register the new parent relationship
    # so the effective-parent matrix is correct when we set matrix_world.
    bpy.context.view_layer.update()

    # Restoring matrix_world makes Blender compute the correct matrix_local /
    # matrix_parent_inverse so the object visually stays in place.
    obj.matrix_world = mat_world


def import_robot_geometry(geo_collection):
    """
    Import Victor_rig_01_low_res_test.obj into geo_collection.

    OBJ is used instead of FBX because the rig FBX contains Maya skin-cluster
    data (joint groups) that crash Blender 4.x's FBX importer.  The OBJ is
    pure geometry — no skeleton — and imports cleanly.

    Steps
    -----
    1. Import OBJ (Blender 3.4+ uses bpy.ops.wm.obj_import).
    2. Auto-scale: measure combined Z-extent; Maya exports cm so ×10 to reach mm.
    3. Move all imported mesh objects into geo_collection.
    4. Set solid display, hide_select (purely visual reference).

    Returns True on success, False if OBJ missing (caller uses proxy boxes).
    """
    if not os.path.exists(_GEO_OBJ):
        print("[VectorRig] Geometry OBJ not found: %s" % _GEO_OBJ)
        print("[VectorRig] Falling back to proxy geometry.")
        return False

    print("[VectorRig] Importing geometry: %s" % os.path.basename(_GEO_OBJ))

    # ── 1. Import OBJ ─────────────────────────────────────────────────────────
    before = set(bpy.data.objects.keys())

    # use_split_groups=True: each OBJ 'g' group becomes a separate mesh object.
    # This lets us parent each body part to its matching control bone.
    # Blender 3.4+ uses wm.obj_import; older builds used import_scene.obj.
    try:
        bpy.ops.wm.obj_import(filepath=_GEO_OBJ, use_split_groups=True)
    except AttributeError:
        bpy.ops.import_scene.obj(filepath=_GEO_OBJ, use_split_groups=True)

    new_objs  = [o for o in bpy.data.objects if o.name not in before]
    mesh_objs = [o for o in new_objs if o.type == "MESH"]

    if not mesh_objs:
        print("[VectorRig] WARNING: no mesh objects in OBJ — using proxy.")
        for o in new_objs:
            bpy.data.objects.remove(o, do_unlink=True)
        return False

    # ── 2. Bake Y-up→Z-up rotation into vertex data ───────────────────────────
    # wm.obj_import stores the Y-up→Z-up conversion as a 90° X rotation on the
    # object rather than baking it into vertices.  If left as an object-level
    # rotation, the local bounding box is in the wrong orientation and the mesh
    # appears offset (below) the skeleton in the viewport.
    # Baking it makes rotation_euler=(0,0,0) and vertices sit directly in
    # Blender world-space orientation.
    bpy.ops.object.select_all(action="DESELECT")
    for obj in mesh_objs:
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    bpy.ops.object.select_all(action="DESELECT")
    print("[VectorRig] Rotation baked into vertex data.")

    # ── 3. Auto-scale ─────────────────────────────────────────────────────────
    # Measure combined Z-extent across all imported meshes.
    z_vals = []
    for obj in mesh_objs:
        for corner in obj.bound_box:
            pt = obj.matrix_world @ mathutils.Vector(corner)
            z_vals.append(pt.z)

    height = (max(z_vals) - min(z_vals)) if z_vals else 0.0
    print("[VectorRig] Geometry Z-extent after import: %.3f BU" % height)

    if   60.0 < height < 110.0:  scale_factor = 1.0          # already mm ✓
    elif  6.0 < height <  11.0:  scale_factor = 10.0         # cm → mm
    elif  0.06 < height < 0.11:  scale_factor = 1000.0       # m → mm
    elif height > 0:
        scale_factor = _ROBOT_HEIGHT_MM / height              # force-fit
        print("[VectorRig] Unknown units — scaling by %.4f" % scale_factor)
    else:
        scale_factor = 1.0

    if scale_factor != 1.0:
        label = {10.0: "cm→mm", 1000.0: "m→mm"}.get(scale_factor,
                 "×%.3f" % scale_factor)
        print("[VectorRig] Scaling geometry %s" % label)
        scale_mat = mathutils.Matrix.Scale(scale_factor, 4)
        for obj in mesh_objs:
            obj.data.transform(scale_mat)       # bake into vertices
            obj.location = obj.location * scale_factor

    # ── 4. Move to collection ─────────────────────────────────────────────────
    for obj in mesh_objs:
        for coll in list(obj.users_collection):
            coll.objects.unlink(obj)
        geo_collection.objects.link(obj)
        obj.display_type = "SOLID"
        obj.hide_select   = True   # cosmetic only — don't clutter selection

    # ── 5. Parent each mesh piece to its matching control bone ────────────────
    # Find the VectorRig armature object (must already exist in the scene).
    arm_obj = bpy.data.objects.get("VectorRig")
    if arm_obj is None or arm_obj.type != "ARMATURE":
        print("[VectorRig] WARNING: VectorRig armature not found — "
              "skipping bone parenting.")
    else:
        bone_counts = {}
        for obj in mesh_objs:
            bone_name = _bone_for_obj(obj.name)
            _parent_to_bone(obj, arm_obj, bone_name)
            bone_counts[bone_name] = bone_counts.get(bone_name, 0) + 1

        print("[VectorRig] Mesh parts parented to bones:")
        for bname, cnt in sorted(bone_counts.items()):
            print("[VectorRig]   %-30s ← %d object(s)" % (bname, cnt))

    print("[VectorRig] Geometry imported: %d mesh objects." % len(mesh_objs))
    return True


def build_proxy_geometry(scene, proxy_collection):
    """
    Build simple mesh proxies that visually represent Vector's body for
    reference while animating.  These objects are purely cosmetic and are
    NOT parented to the armature (no skinning, no constraints).
    """
    # Body
    _add_box("body", (0, 0, BODY_H/2),
             (BODY_W, BODY_D, BODY_H), proxy_collection)

    # Head
    _add_box("head",
             (0, 0, HEAD_Z + HEAD_H/2),
             (HEAD_W, HEAD_D, HEAD_H), proxy_collection)

    # Wheels
    _add_cylinder("wheel_L",
                  (-WHEEL_X, 0, WHEEL_R),
                  WHEEL_R, WHEEL_T * 2, "X", proxy_collection)
    _add_cylinder("wheel_R",
                  ( WHEEL_X, 0, WHEEL_R),
                  WHEEL_R, WHEEL_T * 2, "X", proxy_collection)

    # Lift arm (simple box placeholder)
    _add_box("lift",
             (0, BODY_D/2 + 15, 40),
             (8, 30, 8), proxy_collection)

    # Face screen
    _add_box("face_screen",
             (0, FACE_Y - 1, FACE_Z),
             (HEAD_W - 4, 2, HEAD_H - 4), proxy_collection)

    # Set all proxies to wire display so they don't clutter the viewport
    for obj in proxy_collection.objects:
        obj.display_type = "WIRE"
        obj.hide_select  = True

    print("[VectorRig] Proxy geometry created (%d objects)."
          % len(list(proxy_collection.objects)))


# ── Face camera ────────────────────────────────────────────────────────────────

def create_face_camera(scene, collection):
    """
    Create 'face_cam' — an orthographic camera aimed at Vector's face screen.

    Position: in front of the face screen, looking along +Y toward the face.
    Resolution: 184 × 96 px  (matches the robot display).
    Ortho scale: 184 mm wide  (one robot-unit = one screen pixel in X).

    To use: in Blender, switch to camera view (Numpad 0) and select face_cam.
    The view will exactly frame the face screen at 184×96.
    """
    cam_data = bpy.data.cameras.new("face_cam")
    cam_data.type        = "ORTHO"
    cam_data.ortho_scale = FACE_SCREEN_W        # 32 mm = actual display width
    cam_data.clip_start  = 1.0
    cam_data.clip_end    = 500.0

    cam_obj = bpy.data.objects.new("face_cam", cam_data)
    collection.objects.link(cam_obj)

    # Place camera in front of face screen, looking toward +Y
    cam_z   = FACE_Z                      # same height as face screen
    cam_y   = FACE_Y - 60.0              # 60 mm in front of face
    cam_obj.location       = mathutils.Vector((0.0, cam_y, cam_z))
    # Rotate 90° around X so the camera looks along +Y (into the face)
    cam_obj.rotation_euler = mathutils.Euler((math.radians(90.0), 0.0, 0.0), "XYZ")

    # Configure render output
    scene.camera = cam_obj
    scene.render.resolution_x          = 184
    scene.render.resolution_y          = 96
    scene.render.resolution_percentage = 100
    scene.render.pixel_aspect_x        = 1.0
    scene.render.pixel_aspect_y        = 1.0

    print("[VectorRig] face_cam created at (0, %.1f, %.1f)." % (cam_y, cam_z))
    return cam_obj


# ── Armature custom scene properties ──────────────────────────────────────────

def set_armature_metadata(arm_obj):
    """
    Store robot-level metadata as custom properties on the armature object.
    These are informational only — not read by the export pipeline.
    """
    arm_obj["VECTOR_ANIM_VERSION"]    = "1.0"
    arm_obj["ROBOT_SCREEN_W"]         = 184
    arm_obj["ROBOT_SCREEN_H"]         = 96
    arm_obj["ROBOT_LIFT_MIN_MM"]      = 32.0
    arm_obj["ROBOT_LIFT_MAX_MM"]      = 92.0
    arm_obj["ROBOT_LIFT_ANGLE_MIN"]   = 0.0
    arm_obj["ROBOT_LIFT_ANGLE_MAX"]   = -55.5
    arm_obj["ROBOT_MAX_WHEEL_SPEED"]  = 220.0
    arm_obj["ROBOT_MAX_ROTATION_DEG"] = 300.0
    arm_obj["ROBOT_WHEEL_DIST_MM"]    = 46.0
    arm_obj["ROBOT_WHEEL_DIA_MM"]     = 29.0


# ── Bone constraints (axis locks + mechanical range limits) ────────────────────
#
# Channel assignments (from bone_manager.py):
#   mech_head_ctrl  rotation_euler.X  →  HeadAngle (deg)       range −22…+45°
#   lift_ctrl       rotation_euler.X  →  LiftHeight (deg→mm)   range −55.5…0°
#   moac_ctrl       location.X        →  Forward (mm)          unlimited
#   moac_ctrl       rotation_euler.Z  →  Turn (deg)            unlimited
#   wheel_L/R_ctrl  rotation_euler.Z  →  wheel spin (Maya conv) unlimited
#   backpack/event/face_ctrl  custom props only  →  no loc/rot
#   eye bones       custom props only  →  loc locked; X+Y rot allowed (gaze)
#
def apply_bone_constraints(arm_obj):
    """
    Lock irrelevant axes on every pose bone and add LIMIT_ROTATION constraints
    where mechanical travel stops exist.
    """
    pb = arm_obj.pose.bones

    def _lock(bone_name, loc=(True, True, True), rot=(True, True, True)):
        if bone_name not in pb:
            return
        b = pb[bone_name]
        b.lock_location   = list(loc)
        b.lock_rotation   = list(rot)
        b.lock_rotation_w = True   # lock quaternion W (we use Euler)

    def _limit_rot(bone_name, axis, lo_deg, hi_deg):
        if bone_name not in pb:
            return
        c = pb[bone_name].constraints.new("LIMIT_ROTATION")
        c.name        = "MechanicalStop_%s" % axis.upper()
        c.owner_space = "LOCAL"
        setattr(c, "use_limit_" + axis, True)
        setattr(c, "min_" + axis, math.radians(lo_deg))
        setattr(c, "max_" + axis, math.radians(hi_deg))

    # moac_ctrl: X location (Forward) + Z rotation (Turn)
    _lock("moac_ctrl",
          loc=(False, True, True),   # allow X
          rot=(True,  True, False))  # allow Z

    # mech_head_ctrl: rotation.X only, −22° … +45°
    _lock("mech_head_ctrl", loc=(True,True,True), rot=(False,True,True))
    _limit_rot("mech_head_ctrl", "x", HEAD_ANGLE_MIN_DEG, HEAD_ANGLE_MAX_DEG)

    # lift_ctrl: rotation.X only, −55.5° (raised) … 0° (lowered)
    _lock("lift_ctrl", loc=(True,True,True), rot=(False,True,True))
    _limit_rot("lift_ctrl", "x", LIFT_ANGLE_MAX_DEG, LIFT_ANGLE_MIN_DEG)

    # wheel_L/R_ctrl: rotation.X only (world X = wheel axle through robot body).
    # The wheel bone points straight up (+Z); its local X ≈ world X, which is
    # the correct axle direction for the circular drive sprocket to spin.
    for bname in ("wheel_L_ctrl", "wheel_R_ctrl"):
        _lock(bname, loc=(True,True,True), rot=(False,True,True))

    # backpack / event / face: custom properties only, lock all motion
    for bname in ("backpack_ctrl", "event_ctrl", "face_ctrl"):
        _lock(bname)

    # Eye / lid bones: location locked; X+Y rotation allowed for gaze / blink
    for bname in (
        "mech_eye_L_ctrl", "mech_eye_R_ctrl",
        "mech_L_pupil_ctrl", "mech_R_pupil_ctrl",
        "mech_upperLid_L_ctrl", "mech_upperLid_R_ctrl",
        "mech_lwrLid_L_ctrl",   "mech_lwrLid_R_ctrl",
    ):
        _lock(bname, loc=(True,True,True), rot=(False,False,True))

    # Eye corner bones: custom props only → lock all
    for bname in list(pb.keys()):
        if bname.startswith("eyeCorner_"):
            _lock(bname)

    print("[VectorRig] Bone constraints applied "
          "(head −22/+45°, lift −55.5/0°, all axes locked to DOF).")


# ── Main ───────────────────────────────────────────────────────────────────────

def main():
    args = parse_args()
    output_path = os.path.abspath(args.output)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    print("\n[VectorRig] Building rig → %s\n" % output_path)

    scene = bpy.context.scene
    scene.name = "VectorScene"

    # ── 1. Clear default scene ────────────────────────────────────────────────
    clear_scene()

    # ── 2. Scene settings ─────────────────────────────────────────────────────
    set_scene_units(scene)
    set_scene_fps(scene, fps=30)

    # ── 3. Collections ────────────────────────────────────────────────────────
    master_coll   = scene.collection
    rig_coll      = bpy.data.collections.new("VectorRig")
    geo_coll      = bpy.data.collections.new("VectorGeo")
    master_coll.children.link(rig_coll)
    master_coll.children.link(geo_coll)

    # ── 4. Create armature ────────────────────────────────────────────────────
    arm_obj, arm_data = create_armature(scene, rig_coll)

    # ── 5. Add bones ──────────────────────────────────────────────────────────
    add_bones(arm_obj)

    # ── 6. Custom properties ──────────────────────────────────────────────────
    apply_custom_properties(arm_obj)

    # ── 7. Bone display colours ───────────────────────────────────────────────
    apply_bone_colours(arm_obj)

    # ── 8. Armature metadata ──────────────────────────────────────────────────
    set_armature_metadata(arm_obj)

    # ── 9. Axis locks + mechanical range limits ────────────────────────────────
    apply_bone_constraints(arm_obj)

    # ── 10. Geometry — real mesh or proxy fallback ────────────────────────────
    if not import_robot_geometry(geo_coll):
        build_proxy_geometry(scene, geo_coll)

    # ── 11. Face camera ───────────────────────────────────────────────────────
    create_face_camera(scene, rig_coll)

    # ── 12. Set sensible viewport ─────────────────────────────────────────────
    bpy.context.view_layer.objects.active = arm_obj
    arm_obj.select_set(True)

    # ── 13. Save ──────────────────────────────────────────────────────────────
    bpy.ops.wm.save_mainfile(filepath=output_path)
    print("\n[VectorRig] Saved: %s" % output_path)
    print("[VectorRig] Bones  : %d" % len(arm_obj.pose.bones))
    print("[VectorRig] Done.\n")


if __name__ == "__main__":
    main()
