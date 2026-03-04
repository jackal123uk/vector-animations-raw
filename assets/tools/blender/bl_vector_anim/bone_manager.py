"""
bone_manager.py — Blender port of ankimaya/ctrs_manager.py

Replaces maya.cmds calls with bpy. Provides the bridge between the VectorRig
armature's F-curves and the attribute names used by the JSON exporter.

─── Rig conventions ────────────────────────────────────────────────────────────
The VectorRig armature (vector_rig.blend, Phase 2) must follow these naming and
unit conventions so that the exporter reads correct values:

  Bone name             Property              Unit in Blender
  ─────────────────────────────────────────────────────────────
  mech_head_ctrl        rotation_euler.X      radians  →  degrees in export
  lift_ctrl             rotation_euler.X      radians  →  degrees, then to mm
  moac_ctrl             location.X            mm (scene unit = mm)
  moac_ctrl             rotation_euler.Z      radians  →  degrees
  moac_ctrl["Radius"]   custom property       mm (integer)
  wheel_L_ctrl          rotation_euler.Z      radians  →  degrees
  wheel_R_ctrl          rotation_euler.Z      radians  →  degrees
  backpack_ctrl["Back_R/G/B/A" …]  custom    0.0 – 1.0  float
  event_ctrl["event_trigger"]       custom    int  (enum index)

All bone names here correspond to the Maya x: namespace names with the "x:"
prefix stripped.  For example, Maya's "x:mech_head_ctrl" → "mech_head_ctrl".
────────────────────────────────────────────────────────────────────────────────
"""

import math
import bpy

# ── Armature / bone name constants ───────────────────────────────────────────
ARMATURE_NAME = "VectorRig"

HEAD_BONE     = "mech_head_ctrl"
LIFT_BONE     = "lift_ctrl"
MOAC_BONE     = "moac_ctrl"
WHEEL_L_BONE  = "wheel_L_ctrl"
WHEEL_R_BONE  = "wheel_R_ctrl"
BACKPACK_BONE = "backpack_ctrl"
EVENT_BONE    = "event_ctrl"
EYE_L_BONE    = "mech_eye_L_ctrl"
EYE_R_BONE    = "mech_eye_R_ctrl"
PUPIL_L_BONE  = "mech_L_pupil_ctrl"
PUPIL_R_BONE  = "mech_R_pupil_ctrl"

# Bones that produce no direct JSON output — skip during generic enumeration.
SKIP_BONES = {
    "virtual_all_ctrl",
    "virtual_head_ctrl",
    "mech_all_ctrl",
    "mech_eyes_all_ctrl",
    "eyes_all_ctrl",
}

# ── Backpack light property → (JSON side, RGBA index) ────────────────────────
# Custom properties on backpack_ctrl; values are floats 0.0–1.0.
BACKPACK_LIGHT_PROPS = {
    "Back_R":   ("Back",   0), "Back_G":   ("Back",   1),
    "Back_B":   ("Back",   2), "Back_A":   ("Back",   3),
    "Front_R":  ("Front",  0), "Front_G":  ("Front",  1),
    "Front_B":  ("Front",  2), "Front_A":  ("Front",  3),
    "Middle_R": ("Middle", 0), "Middle_G": ("Middle", 1),
    "Middle_B": ("Middle", 2), "Middle_A": ("Middle", 3),
    "Left_R":   ("Left",   0), "Left_G":   ("Left",   1),
    "Left_B":   ("Left",   2), "Left_A":   ("Left",   3),
    "Right_R":  ("Right",  0), "Right_G":  ("Right",  1),
    "Right_B":  ("Right",  2), "Right_A":  ("Right",  3),
}

# ── Bone → data attribute mapping ────────────────────────────────────────────
# Each key is (bone_name, blender_prop, array_index_or_custom_key).
# Values are (data_attr_name, conversion_function).
#
# data_attr_name must match what anim_data_manager returns, which in turn must
# match what json_exporter and export_for_robot expect.
#
# Conversion functions transform from Blender's internal representation to the
# value that goes into the {frame: value} dict (then further processed by the
# JSON builder — e.g. HeadAngle is stored in degrees here, later rounded to int).

def _rad_to_deg(v):
    return math.degrees(v)

def _identity(v):
    return v

def _round_int(v):
    return int(round(v))

BONE_TO_DATA_ATTR = {
    # ── Head ─────────────────────────────────────────────────────────────────
    # rotation_euler.X in radians → HeadAngle in degrees
    (HEAD_BONE, "rotation_euler", 0): ("HeadAngle", _rad_to_deg),

    # ── Lift ─────────────────────────────────────────────────────────────────
    # rotation_euler.X in radians → ArmLift in degrees
    # (export_for_robot converts degrees → mm via slope-intercept)
    (LIFT_BONE, "rotation_euler", 0): ("ArmLift", _rad_to_deg),

    # ── Body movement (moac combined controller) ──────────────────────────────
    # Location.X in mm (scene set to mm) → Forward in mm
    (MOAC_BONE, "location", 0): ("Forward", _identity),
    # rotation_euler.Z in radians → Turn in degrees
    (MOAC_BONE, "rotation_euler", 2): ("Turn", _rad_to_deg),
    # Custom property → Radius in mm (integer)
    (MOAC_BONE, "custom", "Radius"): ("Radius", _round_int),

    # ── Wheel controllers (alternative to moac; used when individual wheels keyed) ──
    # rotation_euler.Z in radians → WheelL/WheelR in degrees
    (WHEEL_L_BONE, "rotation_euler", 2): ("WheelL", _rad_to_deg),
    (WHEEL_R_BONE, "rotation_euler", 2): ("WheelR", _rad_to_deg),

    # ── Backpack lights ───────────────────────────────────────────────────────
    # Custom properties (0.0–1.0) → light channel values
    (BACKPACK_BONE, "custom", "Back_R"):   ("Back_red_light",      _identity),
    (BACKPACK_BONE, "custom", "Back_G"):   ("Back_green_light",    _identity),
    (BACKPACK_BONE, "custom", "Back_B"):   ("Back_blue_light",     _identity),
    (BACKPACK_BONE, "custom", "Back_A"):   ("Back_brightness_light", _identity),
    (BACKPACK_BONE, "custom", "Front_R"):  ("Front_red_light",     _identity),
    (BACKPACK_BONE, "custom", "Front_G"):  ("Front_green_light",   _identity),
    (BACKPACK_BONE, "custom", "Front_B"):  ("Front_blue_light",    _identity),
    (BACKPACK_BONE, "custom", "Front_A"):  ("Front_brightness_light", _identity),
    (BACKPACK_BONE, "custom", "Middle_R"): ("Middle_red_light",    _identity),
    (BACKPACK_BONE, "custom", "Middle_G"): ("Middle_green_light",  _identity),
    (BACKPACK_BONE, "custom", "Middle_B"): ("Middle_blue_light",   _identity),
    (BACKPACK_BONE, "custom", "Middle_A"): ("Middle_brightness_light", _identity),
    (BACKPACK_BONE, "custom", "Left_R"):   ("Left_red_light",      _identity),
    (BACKPACK_BONE, "custom", "Left_G"):   ("Left_green_light",    _identity),
    (BACKPACK_BONE, "custom", "Left_B"):   ("Left_blue_light",     _identity),
    (BACKPACK_BONE, "custom", "Left_A"):   ("Left_brightness_light", _identity),
    (BACKPACK_BONE, "custom", "Right_R"):  ("Right_red_light",     _identity),
    (BACKPACK_BONE, "custom", "Right_G"):  ("Right_green_light",   _identity),
    (BACKPACK_BONE, "custom", "Right_B"):  ("Right_blue_light",    _identity),
    (BACKPACK_BONE, "custom", "Right_A"):  ("Right_brightness_light", _identity),

    # ── Event trigger ─────────────────────────────────────────────────────────
    (EVENT_BONE, "custom", "event_trigger"): ("event_trigger", _round_int),

    # ── Eye parameters ────────────────────────────────────────────────────────
    # Each eye bone drives custom properties named after the PROC_FACE_DATA keys.
    # E.g. mech_eye_L_ctrl["LeftEyeCenterX"] → "LeftEyeCenterX"
    # The eye bones should have custom properties matching the PROC_FACE_DATA keys.
    # They are iterated dynamically in anim_data_manager rather than listed here.
}

# Build a reverse lookup: data_attr_name → (bone_name, prop, channel, conv_fn)
_DATA_ATTR_TO_BONE = {
    data_attr: (bone, prop, ch, conv)
    for (bone, prop, ch), (data_attr, conv) in BONE_TO_DATA_ATTR.items()
}


# ── Armature / action helpers ─────────────────────────────────────────────────
def get_armature():
    """Return the VectorRig armature object, or None if not found."""
    arm = bpy.data.objects.get(ARMATURE_NAME)
    if arm is None or arm.type != "ARMATURE":
        print("WARNING: Armature '%s' not found in scene." % ARMATURE_NAME)
        return None
    return arm


def get_action(arm=None):
    """Return the active Action on the VectorRig armature, or None."""
    if arm is None:
        arm = get_armature()
    if arm is None:
        return None
    if arm.animation_data and arm.animation_data.action:
        return arm.animation_data.action
    return None


# ── F-curve parsing helpers ───────────────────────────────────────────────────
def _parse_bone_name(data_path):
    """Extract the bone name from a 'pose.bones["name"]…' data path."""
    if 'pose.bones["' in data_path:
        try:
            return data_path.split('pose.bones["')[1].split('"')[0]
        except IndexError:
            pass
    return None


def _parse_prop_info(data_path, array_index):
    """
    Given an F-curve data_path and array_index, return
    (prop_type, channel_key) where:
      prop_type    = "rotation_euler" | "location" | "rotation_quaternion" | "custom" | "other"
      channel_key  = int array index  (for rotation/location)
                   | str property name (for custom properties)
    """
    if '"]["' in data_path:
        # custom property: pose.bones["bone"]["PropName"]
        prop_name = data_path.rsplit('"]["', 1)[-1].rstrip('"]')
        return ("custom", prop_name)
    elif "rotation_euler" in data_path:
        return ("rotation_euler", array_index)
    elif "location" in data_path:
        return ("location", array_index)
    elif "rotation_quaternion" in data_path:
        return ("rotation_quaternion", array_index)
    return ("other", array_index)


def get_fcurves_for_bone(action, bone_name):
    """Return all FCurves in action belonging to bone_name."""
    if action is None:
        return []
    prefix = 'pose.bones["%s"]' % bone_name
    return [fc for fc in action.fcurves if fc.data_path.startswith(prefix)]


def get_keyed_bone_names(action):
    """Return the set of bone names that have at least one non-muted keyframe."""
    if action is None:
        return set()
    names = set()
    for fc in action.fcurves:
        if fc.mute or len(fc.keyframe_points) == 0:
            continue
        bone = _parse_bone_name(fc.data_path)
        if bone and bone not in SKIP_BONES:
            names.add(bone)
    return names


def get_fcurve(action, bone_name, prop_type, channel_key):
    """
    Find a single FCurve by (bone_name, prop_type, channel_key).
    For standard props: channel_key is the int array_index.
    For custom props:   channel_key is the string property name.
    Returns None if not found.
    """
    if action is None:
        return None
    if prop_type == "custom":
        target_path = 'pose.bones["%s"]["%s"]' % (bone_name, channel_key)
        for fc in action.fcurves:
            if fc.data_path == target_path:
                return fc
    else:
        target_path = 'pose.bones["%s"].%s' % (bone_name, prop_type)
        for fc in action.fcurves:
            if fc.data_path == target_path and fc.array_index == channel_key:
                return fc
    return None


def is_fcurve_muted(action, bone_name, prop_type, channel_key):
    """Return True if the specified F-curve is muted (or doesn't exist)."""
    fc = get_fcurve(action, bone_name, prop_type, channel_key)
    if fc is None:
        return True
    return fc.mute


# ── Convenience evaluators ────────────────────────────────────────────────────
def evaluate_bone_attr(action, bone_name, prop_type, channel_key, frame):
    """Evaluate a bone attribute F-curve at the given frame, return raw value."""
    fc = get_fcurve(action, bone_name, prop_type, channel_key)
    if fc is None:
        return None
    return fc.evaluate(frame)


def get_head_angle_deg(action, frame):
    """Evaluate mech_head_ctrl rotation.X and return degrees."""
    raw = evaluate_bone_attr(action, HEAD_BONE, "rotation_euler", 0, frame)
    return math.degrees(raw) if raw is not None else 0.0


def get_lift_angle_deg(action, frame):
    """Evaluate lift_ctrl rotation.X and return degrees."""
    raw = evaluate_bone_attr(action, LIFT_BONE, "rotation_euler", 0, frame)
    return math.degrees(raw) if raw is not None else 0.0
