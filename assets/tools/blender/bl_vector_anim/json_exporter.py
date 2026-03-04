"""
json_exporter.py — Blender port of ankimaya/json_exporter.py

Pure-Python math and JSON-building functions are copied verbatim (Python 2→3).
Maya API calls are replaced by AnimDataManager from anim_data_manager.py.
exporter_config / add_json_node calls are replaced by a simple problem_list.

Public interface (unchanged from Maya version):
    convert_time(time, offset)
    scale_frame(frame_num, start_frame)
    clamp_body_motion_keyframe(kf, frame_num)
    set_move_data_for_frame(move_data, idx, clip_start, trigger_times)
    get_movement_json(anim_data_manager_instance)
    JsonExporter(anim_data_manager_instance)  → .get_backpack_lights_json()
"""

import copy
import math
import os

from .robot_data import (
    PROC_FACE_DATA, is_procedural_face_attr,
    add_procedural_face_keyframe, get_default_procedural_face_keyframe,
    TRIGGER_TIME_KEY, DURATION_TIME_KEY,
    LEFT_EYE_KEY, RIGHT_EYE_KEY,
)
from .robot_config import (
    MAX_WHEEL_SPEED_MMPS, MAX_BODY_ROTATION_SPEED_DEG_PER_SEC,
    MIN_RADIUS_MM, MAX_RADIUS_MM,
)

# ── Timing constants ──────────────────────────────────────────────────────────
ANIM_FPS            = 30.0
HACK_TIMELINE_SCALE = 0.99   # scales 30 fps → 33 ms per frame
TIME_SCALE_HACK     = 0.99   # alias used in export_for_robot
FLOAT_EQUALITY_TOLERANCE = 0.005

# ── JSON node templates ───────────────────────────────────────────────────────
BACKPACK_LIGHT_JSON_NODE = {
    "Name":           "BackpackLightsKeyFrame",
    "Back":           [0.0, 0.0, 0.0, 0.0],
    "Front":          [0.0, 0.0, 0.0, 0.0],
    "Middle":         [0.0, 0.0, 0.0, 0.0],
    "Left":           [0.0, 0.0, 0.0, 0.0],
    "Right":          [0.0, 0.0, 0.0, 0.0],
    "durationTime_ms": 0,
    "triggerTime_ms":  0,
}

AUDIO_ATTR_TO_JSON_ATTR = {
    "volume":       "volumes",
    "timeMs":       "time_ms",
    "probability":  "probabilities",
    "WwiseIdEnum":  "eventIds",
    "curveType":    "curveType",
    "parameterName":"parameterID",
    "value":        "value",
    "stateName":    "stateName",
    "switchName":   "stateName",
    "stateGroupId": "stateGroupId",
    "switchGroupId":"switchGroupId",
}

AUDIO_ACTION_DEFAULT_DICT = {
    "parameters": {"curveType": 0, "time_ms": 0, "parameterID": 0, "value": 0.0},
    "switches":   {"switchGroupId": 0, "stateName": 0},
    "states":     {"stateName": 0, "stateGroupId": 0},
}


# ── Pure-Python helpers (ported verbatim) ─────────────────────────────────────
def convert_time(time, offset=0):
    """Convert a (scaled) frame number to milliseconds."""
    time -= offset
    time = time * 1000 / ANIM_FPS
    return int(round(time, 0))


def scale_frame(frame_num, start_frame):
    return (frame_num - start_frame) * HACK_TIMELINE_SCALE


def unscale_frame(frame):
    return frame / HACK_TIMELINE_SCALE


def is_equal(float1, float2, tol=FLOAT_EQUALITY_TOLERANCE):
    return abs(float2 - float1) < tol


def get_straight_movement_speed(fwd_distance, time_in_seconds):
    """Return integer mm/s speed for a straight movement."""
    if time_in_seconds == 0:
        return 0
    speed = fwd_distance / time_in_seconds
    return int(round(speed))


def clamp_body_motion_keyframe(body_motion_keyframe, frame_num,
                                max_wheel_speed=MAX_WHEEL_SPEED_MMPS,
                                max_rotation_speed=MAX_BODY_ROTATION_SPEED_DEG_PER_SEC,
                                min_radius=MIN_RADIUS_MM, max_radius=MAX_RADIUS_MM):
    """
    Clamp speed and radius to robot hardware limits.
    Returns a message string if clamping occurred, else None.
    Mirrors json_exporter.clamp_body_motion_keyframe().
    """
    if "speed" not in body_motion_keyframe:
        return None

    orig_speed = body_motion_keyframe["speed"]
    speed_units = "mm/sec"

    try:
        radius = float(body_motion_keyframe["radius_mm"])
    except (TypeError, ValueError):
        movement_type = body_motion_keyframe["radius_mm"].lower().replace("_", " ")
    else:
        movement_type = "turn (radius=%s)" % radius
        if body_motion_keyframe["radius_mm"] > max_radius:
            body_motion_keyframe["radius_mm"] = max_radius
        elif body_motion_keyframe["radius_mm"] < min_radius:
            body_motion_keyframe["radius_mm"] = min_radius

    if body_motion_keyframe["radius_mm"] == "TURN_IN_PLACE":
        speed_units = "deg/sec"
        if body_motion_keyframe["speed"] > max_rotation_speed:
            body_motion_keyframe["speed"] = max_rotation_speed
        elif body_motion_keyframe["speed"] < -max_rotation_speed:
            body_motion_keyframe["speed"] = -max_rotation_speed
    elif body_motion_keyframe["speed"] > max_wheel_speed:
        body_motion_keyframe["speed"] = max_wheel_speed
    elif body_motion_keyframe["speed"] < -max_wheel_speed:
        body_motion_keyframe["speed"] = -max_wheel_speed

    if body_motion_keyframe["speed"] != orig_speed:
        return ("The %s movement at frame %s has been clamped from %s to %s %s"
                % (movement_type, frame_num, orig_speed,
                   body_motion_keyframe["speed"], speed_units))
    return None


def set_move_data_for_frame(move_data_combined, idx, clip_start, trigger_times):
    """
    Build one BodyMotionKeyFrame dict from consecutive move_data entries.
    Returns (keyframe_dict_or_None, message_or_None).
    Ported verbatim from json_exporter.set_move_data_for_frame().
    """
    this_frame = move_data_combined[idx]

    try:
        next_frame = move_data_combined[idx + 1]
    except IndexError:
        msg = ("keyframe %s - end frame, all movement processed until "
               "frame = %s" % (idx, unscale_frame(this_frame["Time"])))
        return (None, msg)

    fwd_delta    = next_frame["Forward"] - this_frame["Forward"]
    turn_delta   = next_frame["Turn"]    - this_frame["Turn"]
    trigger_ms   = convert_time(this_frame["Time"])
    duration_ms  = convert_time(next_frame["Time"], offset=this_frame["Time"])
    time_seconds = duration_ms / 1000.0

    if trigger_ms in trigger_times:
        return (None, "Multiple movement keyframes at time %s" % trigger_ms)
    trigger_times.append(trigger_ms)

    curr = {
        "triggerTime_ms":  trigger_ms,
        "durationTime_ms": duration_ms,
        "Name":            "BodyMotionKeyFrame",
    }

    if next_frame.get("Reset"):
        return (None, "keyframe %s - empty reset (frame = %s)"
                % (idx + 1, unscale_frame(next_frame["Time"])))

    if fwd_delta != 0 and next_frame["Radius"] == 0 and turn_delta == 0:
        curr["radius_mm"] = "STRAIGHT"
        curr["speed"] = get_straight_movement_speed(fwd_delta, time_seconds)

    elif fwd_delta == 0 and next_frame["Radius"] == 0 and turn_delta != 0:
        curr["radius_mm"] = "TURN_IN_PLACE"
        curr["speed"] = int(round(turn_delta / time_seconds))

    elif fwd_delta == 0 and next_frame["Radius"] != 0 and turn_delta != 0:
        curr["radius_mm"] = int(round(next_frame["Radius"]))
        rot_rad  = math.radians(turn_delta)
        arc_len  = curr["radius_mm"] * rot_rad
        curr["speed"] = int(round(arc_len / time_seconds))

    elif fwd_delta == 0 and turn_delta == 0:
        return (None, "keyframe %s - no body movement at time %s for %s ms"
                % (idx, trigger_ms, duration_ms))

    else:
        raise ValueError(
            "Undefined movement: fwd_delta=%s turn_delta=%s radius=%s at frame %s"
            % (fwd_delta, turn_delta, next_frame["Radius"],
               unscale_frame(this_frame["Time"])))

    msg = clamp_body_motion_keyframe(curr, unscale_frame(clip_start + next_frame["Time"]))
    return (curr, msg)


# ── Movement JSON builder ─────────────────────────────────────────────────────
def get_movement_json(anim_data_manager):
    """
    Build the list of BodyMotionKeyFrame dicts from an AnimDataManager.
    Returns the list (may be empty), plus a list of message strings.
    """
    move_data = anim_data_manager.get_move_data()
    if not move_data:
        return [], []

    clip_start = anim_data_manager.start_frame * HACK_TIMELINE_SCALE
    json_arr   = []
    msgs       = []
    trigger_times = []

    for idx in range(len(move_data)):
        curr, msg = set_move_data_for_frame(move_data, idx, clip_start, trigger_times)
        if msg:
            msgs.append(msg)
        if curr:
            json_arr.append(curr)

    return json_arr, msgs


# ── Backpack lights JSON builder ──────────────────────────────────────────────
class JsonExporter:
    """
    Backpack-lights exporter.  Wraps an AnimDataManager and exposes
    get_backpack_lights_json() — matching the Maya JsonExporter interface.
    """

    def __init__(self, anim_data_manager):
        self._lights_data = anim_data_manager.get_lights_data()

    def get_backpack_lights_json(self):
        """Return list of BackpackLightsKeyFrame dicts (skips the final frame)."""
        json_nodes = []
        frame_nums = sorted(self._lights_data.keys())
        for idx in range(len(frame_nums) - 1):
            node = self._generate_node(frame_nums[idx], frame_nums[idx + 1])
            if node is not None:
                json_nodes.append(node)
        return json_nodes

    def _generate_node(self, current_frame, next_frame):
        duration   = convert_time(next_frame, offset=current_frame)
        if duration < FLOAT_EQUALITY_TOLERANCE:
            return None
        trigger_ms = convert_time(current_frame)

        node = copy.copy(BACKPACK_LIGHT_JSON_NODE)
        node["durationTime_ms"] = duration
        node["triggerTime_ms"]  = trigger_ms

        for side, rgba_values in self._lights_data[current_frame].items():
            node[side.capitalize()] = rgba_values

        return node


# ── Face / head / lift JSON builder ──────────────────────────────────────────
class JsonAnimClip:
    """
    Builds the complete JSON array for one AnimClip.
    Replaces the Maya JsonAnimClip class by reading from a Blender AnimDataManager.
    """

    def __init__(self, clip_info, anim_data_manager, problem_list=None):
        self.clip_info   = clip_info
        self.clip_start  = clip_info["clip_start"]
        self.clip_end    = clip_info["clip_end"]
        self.adm         = anim_data_manager
        self.anim_data   = anim_data_manager.anim_data or {}
        self.json_arr    = []
        self.problem_list = problem_list if problem_list is not None else []

    def fill_face_head_lift_data(self):
        """
        Populate json_arr with ProceduralFaceKeyFrame, HeadAngleKeyFrame,
        and LiftHeightKeyFrame entries.
        """
        from . import export_for_robot as efr

        proc_face_keyframes = {}
        head_angle_keyframes = []

        for curr_attr, frame_data in self.anim_data.items():
            is_face = is_procedural_face_attr(curr_attr)
            frame_nums = sorted(frame_data.keys())

            for idx, frame_num in enumerate(frame_nums):
                trigger_ms = int(convert_time(frame_num))

                if is_face:
                    if idx > 0 and abs(frame_num - frame_nums[idx - 1]) <= FLOAT_EQUALITY_TOLERANCE:
                        continue
                    add_procedural_face_keyframe(
                        curr_attr, trigger_ms, 0,
                        frame_data[frame_num],
                        proc_face_keyframes)

                elif curr_attr in ("HeadAngle", "ArmLift"):
                    if idx >= len(frame_nums) - 1:
                        continue
                    next_frame = frame_nums[idx + 1]
                    if abs(frame_num - next_frame) <= FLOAT_EQUALITY_TOLERANCE:
                        continue
                    if frame_data[frame_num] == frame_data[next_frame] and idx != 0:
                        continue

                    keyframe_value = frame_data[next_frame]
                    duration_ms    = int(convert_time(next_frame, offset=frame_num))

                    if curr_attr == "HeadAngle":
                        node = efr.get_head_angle_keyframe_json(
                            keyframe_value, trigger_ms, duration_ms)
                        if node is not None:
                            self.json_arr.append(node)
                            head_angle_keyframes.append(keyframe_value)

                    elif curr_attr == "ArmLift":
                        height_mm = efr.get_lift_height_from_angle(keyframe_value)
                        node = {
                            "height_mm":          int(round(height_mm)),
                            "heightVariability_mm": 0,
                            TRIGGER_TIME_KEY:     trigger_ms,
                            DURATION_TIME_KEY:    duration_ms,
                            "Name":               "LiftHeightKeyFrame",
                        }
                        self.json_arr.append(node)

        # Append procedural face keyframes in trigger-time order
        for trigger_time in sorted(proc_face_keyframes):
            self.json_arr.append(proc_face_keyframes[trigger_time])

    def fill_movement_data(self):
        """Populate json_arr with BodyMotionKeyFrame entries."""
        movement_json, msgs = get_movement_json(self.adm)
        self.problem_list.extend([m for m in msgs if m])
        if movement_json:
            movement_json = sorted(movement_json,
                                   key=lambda kf: kf[TRIGGER_TIME_KEY])
            self.json_arr.extend(movement_json)

    def fill_lights_data(self):
        """Populate json_arr with BackpackLightsKeyFrame entries."""
        je = JsonExporter(self.adm)
        lights_json = je.get_backpack_lights_json()
        if lights_json:
            self.json_arr.extend(lights_json)

    def fill_event_data(self, event_keyframes):
        """Populate json_arr with EventKeyFrame entries."""
        if not event_keyframes:
            return
        event_json = get_event_json(event_keyframes,
                                    self.clip_start, self.clip_end,
                                    self.problem_list)
        if event_json:
            self.json_arr.extend(event_json)

    def fill_audio_data(self, grouped_audio_keyframes, clip_name):
        """Populate json_arr with RobotAudioKeyFrame entries (stub)."""
        # Full Wwise audio support is in Phase 5. For now we just log a note
        # if audio data is present.
        if grouped_audio_keyframes:
            print("[json_exporter] Audio keyframes present — "
                  "Wwise export not yet implemented in Blender add-on.")

    def build(self, grouped_audio_keyframes=None, event_keyframes=None):
        """Run all fill_ steps and return the completed json_arr."""
        self.fill_face_head_lift_data()
        self.fill_movement_data()
        self.fill_lights_data()
        self.fill_event_data(event_keyframes or {})
        self.fill_audio_data(grouped_audio_keyframes or {}, self.clip_info["clip_name"])
        return self.json_arr


# ── Event JSON ────────────────────────────────────────────────────────────────
def get_event_json(event_keyframes, clip_start, clip_end, problem_list):
    """
    Build EventKeyFrame nodes from {frame: event_name} dict.
    Mirrors json_exporter.get_event_json().
    """
    json_arr = []
    for frame_num in sorted(event_keyframes.keys()):
        if frame_num < clip_start or frame_num > clip_end:
            continue
        event_name = event_keyframes[frame_num]
        if not event_name:
            continue
        trigger_ms = convert_time(frame_num - clip_start)
        json_arr.append({
            "Name":           "EventKeyFrame",
            "triggerTime_ms": trigger_ms,
            "event_id":       str(event_name).upper(),
        })
    return json_arr


# ── Audio grouping helper (kept for future use) ───────────────────────────────
def group_audio_by_frame_num(grouped_audio_keyframes):
    """
    Group audio keyframe data by frame number.
    Pure Python — ported verbatim from Maya version (Python 2→3).
    """
    all_frames = []
    actions_by_frame = {}
    for action, keyframes in grouped_audio_keyframes.items():
        for attr, values in keyframes.items():
            if values[1]:
                all_frames.extend(values[1])
    all_frames = list(set(all_frames))
    for frame in all_frames:
        actions_by_frame[frame] = {}
        for action, keyframes in grouped_audio_keyframes.items():
            actions_by_frame[frame][action] = {}
            for attr, values in keyframes.items():
                if values[1] and frame in values[1]:
                    frame_idx = values[1].index(frame)
                    actions_by_frame[frame][action][attr] = values[0][frame_idx]
    return actions_by_frame
