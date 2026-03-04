"""
anim_data_manager.py — Blender port of ankimaya/anim_data_manager.py

Original purpose:
  Instead of baking Maya's data_node, query times where controllers have keys
  and populate animation data from the data_node's attributes.

Blender equivalent:
  Read F-curves directly from the VectorRig armature's active Action.
  Map each F-curve to the data-attribute name that json_exporter expects
  (HeadAngle, ArmLift, Forward, Turn, Radius, light channels, face params…)
  using the BONE_TO_DATA_ATTR table in bone_manager.py.

The public API (AnimDataManager class, get_anim_data, get_move_data,
get_lights_data) is kept identical to the Maya original so that
json_exporter.py and export_for_robot.py need minimal changes.
"""

import copy
import math

import bpy

from . import bone_manager
from .bone_manager import (
    BONE_TO_DATA_ATTR, MOAC_BONE, BACKPACK_BONE,
    get_fcurves_for_bone, get_fcurve, _parse_bone_name, _parse_prop_info,
)
from . import robot_data as rd          # PROC_FACE_DATA, is_procedural_face_attr

# ── Timing constants (match Maya originals) ───────────────────────────────────
HACK_TIMELINE_SCALE   = 0.99
FLOAT_EQUALITY_TOLERANCE = 0.05

# Colour multipliers for backpack lights (kept at 1.0 — adjust if rig differs)
RED_MULTIPLIER   = 1.0
GREEN_MULTIPLIER = 1.0
BLUE_MULTIPLIER  = 1.0

# The colour slot index used by the "brightness" channel in the RGBA array.
_BRIGHTNESS_IDX = 0   # same slot as red (matches Maya original behaviour)

# Bones that carry no animation data for export
_SKIP_BONES = bone_manager.SKIP_BONES | {"virtual_all_ctrl", "event_ctrl"}


# ── Helper: extract all keyframe times from an action within a frame range ────
def _get_keyed_frames_from_action(action, start_frame, end_frame, skip_bones=None):
    """
    Collect the union of all keyframe frame-numbers across all non-muted
    F-curves in action, within [start_frame, end_frame].
    Returns a sorted list with start_frame and end_frame always included.
    """
    if skip_bones is None:
        skip_bones = _SKIP_BONES
    frames = {start_frame, end_frame}
    for fc in action.fcurves:
        if fc.mute:
            continue
        bone = _parse_bone_name(fc.data_path)
        if bone and bone in skip_bones:
            continue
        for kp in fc.keyframe_points:
            f = kp.co[0]
            if start_frame <= f <= end_frame:
                frames.add(f)
    return sorted(frames)


# ── Keyframe deduplication (ported verbatim from anim_data_manager.py) ────────
def _remove_close_keyframes(keyframes):
    """
    Remove consecutive keyframes that are closer than FLOAT_EQUALITY_TOLERANCE.
    Assumes keyframes is already sorted.
    """
    if not keyframes:
        return []
    reduced = []
    idx = 0
    while idx < len(keyframes):
        first = keyframes[idx]
        try:
            second = keyframes[idx + 1]
        except IndexError:
            reduced.append(first)
            break
        if (second - first) < FLOAT_EQUALITY_TOLERANCE:
            reduced.append(first)
            idx += 2
        else:
            reduced.append(first)
            idx += 1
    return reduced


def _remove_multiple_close_keyframes(keyframes):
    """Repeatedly deduplicate until stable."""
    prev = keyframes
    while True:
        curr = _remove_close_keyframes(prev)
        if curr == prev:
            return curr
        prev = curr


# ── AnimDataManager ───────────────────────────────────────────────────────────
class AnimDataManager:
    """
    Collects animation data from the VectorRig armature's Action for a single
    clip (start_frame … end_frame) and exposes it in the same shape as the
    Maya AnimDataManager so that json_exporter / export_for_robot can use it
    unchanged.

    Key attributes (same names as Maya version):
        keyed_frames     : sorted list of all frame numbers in the clip
        anim_data        : {data_attr_name: {scaled_frame: value}}
        movement_frames  : list of frames where body-motion keys exist
        messages_for_user: list of warning / info strings
    """

    def __init__(self, arm, action, start_frame, end_frame,
                 check_muted=True, full_setup=True):
        self.arm         = arm
        self.action      = action
        self.start_frame = round(start_frame, 5)
        self.end_frame   = end_frame

        self.messages_for_user = []
        self.movement_frames   = []

        # Build the attr → {frame: value} mapping
        self._data_attrs_ctrs  = {}   # {data_attr_name: (bone, prop, ch, conv)}
        self._build_attr_map()

        if check_muted:
            self._warn_if_muted(bone_manager.EVENT_BONE)
            self._warn_if_muted(bone_manager.MOAC_BONE)
            self._warn_if_muted(bone_manager.BACKPACK_BONE)

        if full_setup:
            raw_frames = _get_keyed_frames_from_action(
                action, start_frame, end_frame)
            raw_frames.sort()
            self.keyed_frames = _remove_multiple_close_keyframes(raw_frames)
            self.anim_data    = self.get_anim_data()
        else:
            self.keyed_frames = None
            self.anim_data    = None

    # ── Internal builders ─────────────────────────────────────────────────────
    def _build_attr_map(self):
        """
        Populate _data_attrs_ctrs from BONE_TO_DATA_ATTR filtered to
        F-curves that actually exist and are not muted in the action.

        Also auto-detects eye custom-property F-curves (PROC_FACE_DATA attrs).
        """
        for (bone, prop, ch), (data_attr, conv) in BONE_TO_DATA_ATTR.items():
            fc = get_fcurve(self.action, bone, prop, ch)
            if fc is None or fc.mute:
                continue
            if len(fc.keyframe_points) == 0:
                continue
            self._data_attrs_ctrs[data_attr] = (bone, prop, ch, conv)

        # Auto-detect eye bone custom properties that match PROC_FACE_DATA keys.
        # "face_ctrl" carries the 6 face-level params: FaceCenterX/Y, FaceScaleX/Y,
        # FaceAngle, ScanlineOpacity — which live in PROC_FACE_DATA but are NOT
        # per-eye array params (array_idx == -1 in PROC_FACE_DATA).
        eye_bones = [
            bone_manager.EYE_L_BONE, bone_manager.EYE_R_BONE,
            bone_manager.PUPIL_L_BONE, bone_manager.PUPIL_R_BONE,
            "mech_upperLid_L_ctrl", "mech_upperLid_R_ctrl",
            "mech_lwrLid_L_ctrl",   "mech_lwrLid_R_ctrl",
            "face_ctrl",    # FaceCenterX/Y, FaceScaleX/Y, FaceAngle, ScanlineOpacity
        ]
        for bone in eye_bones:
            for fc in get_fcurves_for_bone(self.action, bone):
                if fc.mute or len(fc.keyframe_points) == 0:
                    continue
                prop_type, ch = _parse_prop_info(fc.data_path, fc.array_index)
                if prop_type != "custom":
                    continue
                if ch in rd.PROC_FACE_DATA:
                    self._data_attrs_ctrs[ch] = (bone, prop_type, ch, lambda v: v)

    def _warn_if_muted(self, bone_name):
        """Add a message if all of a bone's F-curves are muted (or absent)."""
        fcs = get_fcurves_for_bone(self.action, bone_name)
        if not fcs or all(fc.mute for fc in fcs):
            msg = ("%s will not be exported (muted or no keyable attrs)"
                   % bone_name)
            if msg not in self.messages_for_user:
                self.messages_for_user.append(msg)

    # ── Frame scaling (matches Maya original) ─────────────────────────────────
    def scale_frame(self, frame_num):
        """Scale a frame relative to clip start, applying the 0.99 timing hack."""
        return (frame_num - self.start_frame) * HACK_TIMELINE_SCALE

    # ── Values for a single attribute ─────────────────────────────────────────
    def get_values_for_attr(self, data_attr, use_absolute_frames=False):
        """
        Get {scaled_frame: value} for one data attribute.
        Reads keyframe times from the driving F-curve and evaluates it there.
        """
        if data_attr not in self._data_attrs_ctrs:
            return {}
        bone, prop, ch, conv = self._data_attrs_ctrs[data_attr]
        fc = get_fcurve(self.action, bone, prop, ch)
        if fc is None:
            return {}

        result = {}
        for kp in fc.keyframe_points:
            f = kp.co[0]
            if self.start_frame <= f <= self.end_frame:
                raw_value = fc.evaluate(f)
                value = conv(raw_value)
                key = f if use_absolute_frames else self.scale_frame(f)
                result[key] = value
        return result

    # ── Full anim_data dict ────────────────────────────────────────────────────
    def get_anim_data(self, use_absolute_frames=False, face_only=False):
        """
        Returns {data_attr_name: {frame: value}} for all attributes.
        Mirrors AnimDataManager.get_anim_data() from the Maya version.
        """
        anim_data = {}
        for data_attr in self._data_attrs_ctrs:
            if face_only and not rd.is_procedural_face_attr(data_attr):
                continue
            anim_data[data_attr] = self.get_values_for_attr(
                data_attr, use_absolute_frames)
        return anim_data

    # ── Movement data ─────────────────────────────────────────────────────────
    def _get_frames_for_bone(self, bone_name):
        """Collect unique frame numbers keyed on any F-curve of bone_name."""
        frames = set()
        for fc in get_fcurves_for_bone(self.action, bone_name):
            if fc.mute:
                continue
            for kp in fc.keyframe_points:
                f = kp.co[0]
                if self.start_frame <= f <= self.end_frame:
                    frames.add(f)
        return sorted(frames)

    def _eval_moac(self, frame_num):
        """Evaluate Forward, Turn, Radius on moac_ctrl at frame_num."""
        def _eval(prop, ch):
            fc = get_fcurve(self.action, MOAC_BONE, prop, ch)
            return fc.evaluate(frame_num) if fc else 0.0

        fwd = _eval("location", 0)                    # X in mm
        turn = math.degrees(_eval("rotation_euler", 2))  # Z in deg
        # Radius is a custom integer property
        fc_r = get_fcurve(self.action, MOAC_BONE, "custom", "Radius")
        radius = int(round(fc_r.evaluate(frame_num))) if fc_r else 0
        return {"Forward": fwd, "Turn": turn, "Radius": radius}

    def get_move_data(self):
        """
        Returns [{Forward, Turn, Radius, Time, Reset}, …] for moac_ctrl.
        Mirrors AnimDataManager.get_move_data() from the Maya version.
        """
        moac_frames = self._get_frames_for_bone(MOAC_BONE)
        if not moac_frames:
            return []

        all_frames = sorted(set(
            [self.start_frame] + moac_frames + [self.end_frame]))
        all_frames = _remove_multiple_close_keyframes(all_frames)

        self.movement_frames = all_frames

        move_data = []
        for frame_num in all_frames:
            vals = self._eval_moac(frame_num)
            entry = {
                "Forward": round(vals["Forward"]),
                "Turn":    round(vals["Turn"]),
                "Radius":  vals["Radius"],
                "Time":    self.scale_frame(frame_num),
                "Reset":   False,
            }
            move_data.append(entry)
        return move_data

    # ── Backpack lights ───────────────────────────────────────────────────────
    def get_lights_data(self):
        """
        Returns {scaled_frame: {side: [R, G, B, A]}} for backpack lights.
        Mirrors AnimDataManager.get_lights_data() from the Maya version.
        """
        backpack_frames = self._get_frames_for_bone(BACKPACK_BONE)
        if not backpack_frames:
            return {}

        # Ensure start / end are included
        all_frames = sorted(set(
            [self.start_frame] + backpack_frames + [self.end_frame]))
        all_frames = _remove_multiple_close_keyframes(all_frames)

        lights_data = {}
        for frame_num in all_frames:
            frame_result = {}
            for prop_name, (side, rgba_idx) in bone_manager.BACKPACK_LIGHT_PROPS.items():
                fc = get_fcurve(self.action, BACKPACK_BONE, "custom", prop_name)
                if fc is None:
                    continue
                value = fc.evaluate(frame_num)
                value = max(0.0, min(1.0, value))   # clamp
                if side not in frame_result:
                    frame_result[side] = [0.0, 0.0, 0.0, 0.0]
                frame_result[side][rgba_idx] = value
            scaled = self.scale_frame(frame_num)
            lights_data[scaled] = frame_result
        return lights_data
