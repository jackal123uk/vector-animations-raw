"""
robot_data.py — Ported from ankimaya/robot_data.py (pure Python, no Maya deps).

Contains PROC_FACE_DATA mapping and ProceduralFaceKeyFrame helpers.
This file is a direct port: Python 2 → 3 (iteritems → items, etc.).
The PROC_FACE_DATA dict, PROC_FACE_ATTRS, and related constants are identical
to the Maya version so exported JSON is byte-compatible.
"""

import copy

# ── Eye / face bone name used to look up eye controls ─────────────────────────
EYES_CTRL = "eyes_all_ctrl"   # stripped of x: prefix

NUM_PROCEDURAL_FRAMES = 25    # per-eye parameter count (0..24)

# ── JSON key constants ────────────────────────────────────────────────────────
FRAME_TYPE_KEY       = "Name"
FACE_ANGLE_KEY       = "faceAngle"
FACE_CENTER_X_KEY    = "faceCenterX"
FACE_CENTER_Y_KEY    = "faceCenterY"
FACE_SCALE_X_KEY     = "faceScaleX"
FACE_SCALE_Y_KEY     = "faceScaleY"
SCANLINE_OPACITY_KEY = "scanlineOpacity"
LEFT_EYE_KEY         = "leftEye"
RIGHT_EYE_KEY        = "rightEye"
TRIGGER_TIME_KEY     = "triggerTime_ms"
DURATION_TIME_KEY    = "durationTime_ms"

# ── Default / empty keyframe template ─────────────────────────────────────────
EMPTY_PROC_FACE_KEYFRAME = {
    FRAME_TYPE_KEY:       "ProceduralFaceKeyFrame",
    FACE_ANGLE_KEY:       0.0,
    FACE_CENTER_X_KEY:    0.0,
    FACE_CENTER_Y_KEY:    0.0,
    FACE_SCALE_X_KEY:     1.0,
    FACE_SCALE_Y_KEY:     1.0,
    SCANLINE_OPACITY_KEY: 1.0,
    LEFT_EYE_KEY:         [0] * NUM_PROCEDURAL_FRAMES,
    RIGHT_EYE_KEY:        [0] * NUM_PROCEDURAL_FRAMES,
    TRIGGER_TIME_KEY:     None,
    DURATION_TIME_KEY:    0,
}

# Per-eye array indices with special non-zero defaults
CENTER_X_IDX        = 0
SCALE_X_IDX         = 2
SCALE_Y_IDX         = 3
EYE_CORNER_RADIUS_IDXS = range(5, 13)  # indices 5–12
SATURATION_IDX      = 19
LIGHTNESS_IDX       = 20

# ── PROC_FACE_DATA ─────────────────────────────────────────────────────────────
# Maps attribute name → (json_key, array_index).
# json_key is one of: FACE_*_KEY (scalar, index=-1) or LEFT/RIGHT_EYE_KEY (array).
#
# WARNING: Left/Right are swapped here because vision engineering uses
# screen-left while animation uses character-left. This matches the Maya original.

PROC_FACE_DATA = {
    "FaceCenterX":      (FACE_CENTER_X_KEY,    -1),
    "FaceCenterY":      (FACE_CENTER_Y_KEY,    -1),
    "FaceScaleX":       (FACE_SCALE_X_KEY,     -1),
    "FaceScaleY":       (FACE_SCALE_Y_KEY,     -1),
    "FaceAngle":        (FACE_ANGLE_KEY,        -1),
    "ScanlineOpacity":  (SCANLINE_OPACITY_KEY,  -1),

    # ── Left eye in animation coords → rightEye in JSON ──────────────────────
    "LeftEyeCenterX":          (RIGHT_EYE_KEY, CENTER_X_IDX),
    "LeftEyeCenterY":          (RIGHT_EYE_KEY, 1),
    "LeftEyeScaleX":           (RIGHT_EYE_KEY, SCALE_X_IDX),
    "LeftEyeScaleY":           (RIGHT_EYE_KEY, SCALE_Y_IDX),
    "LeftEyeAngle":            (RIGHT_EYE_KEY, 4),
    "Eye_Corner_L_Inner_Lower_X": (RIGHT_EYE_KEY, 5),
    "Eye_Corner_L_Inner_Lower_Y": (RIGHT_EYE_KEY, 6),
    "Eye_Corner_L_Inner_Upper_X": (RIGHT_EYE_KEY, 7),
    "Eye_Corner_L_Inner_Upper_Y": (RIGHT_EYE_KEY, 8),
    "Eye_Corner_L_Outer_Upper_X": (RIGHT_EYE_KEY, 9),
    "Eye_Corner_L_Outer_Upper_Y": (RIGHT_EYE_KEY, 10),
    "Eye_Corner_L_Outer_Lower_X": (RIGHT_EYE_KEY, 11),
    "Eye_Corner_L_Outer_Lower_Y": (RIGHT_EYE_KEY, 12),
    "LeftEyeUpperLidY":        (RIGHT_EYE_KEY, 13),
    "LeftEyeUpperLidAngle":    (RIGHT_EYE_KEY, 14),
    "Left_Eye_Upper_Lid_Bend": (RIGHT_EYE_KEY, 15),
    "LeftEyeLowerLidY":        (RIGHT_EYE_KEY, 16),
    "LeftEyeLowerLidAngle":    (RIGHT_EYE_KEY, 17),
    "Left_Eye_Lower_Lid_Bend": (RIGHT_EYE_KEY, 18),
    "LeftEyeSaturation":       (RIGHT_EYE_KEY, SATURATION_IDX),
    "LeftEyeLightness":        (RIGHT_EYE_KEY, LIGHTNESS_IDX),
    "LeftEyeGlowSize":         (RIGHT_EYE_KEY, 21),
    "LeftHotSpotCenterX":      (RIGHT_EYE_KEY, 22),
    "LeftHotSpotCenterY":      (RIGHT_EYE_KEY, 23),
    "LeftGlowLightness":       (RIGHT_EYE_KEY, 24),

    # ── Right eye in animation coords → leftEye in JSON ───────────────────────
    "RightEyeCenterX":          (LEFT_EYE_KEY, CENTER_X_IDX),
    "RightEyeCenterY":          (LEFT_EYE_KEY, 1),
    "RightEyeScaleX":           (LEFT_EYE_KEY, SCALE_X_IDX),
    "RightEyeScaleY":           (LEFT_EYE_KEY, SCALE_Y_IDX),
    "RightEyeAngle":            (LEFT_EYE_KEY, 4),
    "Eye_Corner_R_Inner_Lower_X": (LEFT_EYE_KEY, 5),
    "Eye_Corner_R_Inner_Lower_Y": (LEFT_EYE_KEY, 6),
    "Eye_Corner_R_Inner_Upper_X": (LEFT_EYE_KEY, 7),
    "Eye_Corner_R_Inner_Upper_Y": (LEFT_EYE_KEY, 8),
    "Eye_Corner_R_Outer_Upper_X": (LEFT_EYE_KEY, 9),
    "Eye_Corner_R_Outer_Upper_Y": (LEFT_EYE_KEY, 10),
    "Eye_Corner_R_Outer_Lower_X": (LEFT_EYE_KEY, 11),
    "Eye_Corner_R_Outer_Lower_Y": (LEFT_EYE_KEY, 12),
    "RightEyeUpperLidY":        (LEFT_EYE_KEY, 13),
    "RightEyeUpperLidAngle":    (LEFT_EYE_KEY, 14),
    "Right_Eye_Upper_Lid_Bend": (LEFT_EYE_KEY, 15),
    "RightEyeLowerLidY":        (LEFT_EYE_KEY, 16),
    "RightEyeLowerLidAngle":    (LEFT_EYE_KEY, 17),
    "Right_Eye_Lower_Lid_Bend": (LEFT_EYE_KEY, 18),
    "RightEyeSaturation":       (LEFT_EYE_KEY, SATURATION_IDX),
    "RightEyeLightness":        (LEFT_EYE_KEY, LIGHTNESS_IDX),
    "RightEyeGlowSize":         (LEFT_EYE_KEY, 21),
    "RightHotSpotCenterX":      (LEFT_EYE_KEY, 22),
    "RightHotSpotCenterY":      (LEFT_EYE_KEY, 23),
    "RightGlowLightness":       (LEFT_EYE_KEY, 24),
}

PROC_FACE_ATTRS = set(PROC_FACE_DATA.keys())


# ── Helpers ────────────────────────────────────────────────────────────────────
def is_procedural_face_attr(attr_name):
    """Return True if attr_name is a ProceduralFaceKeyFrame attribute."""
    return attr_name in PROC_FACE_ATTRS


def get_default_procedural_face_keyframe():
    """
    Return a ProceduralFaceKeyFrame with non-zero defaults that match the
    Maya rig's resting eye state (same values as the Maya original).
    """
    kf = copy.deepcopy(EMPTY_PROC_FACE_KEYFRAME)

    # Eye center X defaults (mirrored L/R)
    kf[RIGHT_EYE_KEY][CENTER_X_IDX] = -7.316   # LeftEyeCenterX  → rightEye[0]
    kf[LEFT_EYE_KEY][CENTER_X_IDX]  =  8.107   # RightEyeCenterX → leftEye[0]

    # Eye scale defaults
    for eye_key in (LEFT_EYE_KEY, RIGHT_EYE_KEY):
        kf[eye_key][SCALE_X_IDX] = 1.517
        kf[eye_key][SCALE_Y_IDX] = 1.145
        # Eye corner radius (indices 5–12)
        for idx in EYE_CORNER_RADIUS_IDXS:
            kf[eye_key][idx] = 0.6
        kf[eye_key][SATURATION_IDX] = 1.0
        kf[eye_key][LIGHTNESS_IDX]  = 1.0

    return kf


def add_procedural_face_keyframe(curr_attr, trigger_time_ms, duration_time_ms,
                                  value, proc_face_keyframes):
    """
    Insert or update a ProceduralFaceKeyFrame entry in proc_face_keyframes.
    proc_face_keyframes is a dict keyed by trigger_time_ms.

    This is a simplified port of the Maya original — it no longer interpolates
    missing attributes from the data_node (that was needed because Maya stored
    each parameter on a separate controller channel; in Blender each eye bone
    directly carries its own custom properties, so all parameters are explicit).
    """
    if curr_attr not in PROC_FACE_DATA:
        return

    json_key, array_idx = PROC_FACE_DATA[curr_attr]

    # Create keyframe entry if it doesn't exist yet
    if trigger_time_ms not in proc_face_keyframes:
        proc_face_keyframes[trigger_time_ms] = get_default_procedural_face_keyframe()
        proc_face_keyframes[trigger_time_ms][TRIGGER_TIME_KEY] = trigger_time_ms
        proc_face_keyframes[trigger_time_ms][DURATION_TIME_KEY] = duration_time_ms

    kf = proc_face_keyframes[trigger_time_ms]

    if array_idx == -1:
        # Scalar face parameter
        kf[json_key] = value
    else:
        # Per-eye array parameter
        kf[json_key][array_idx] = value
