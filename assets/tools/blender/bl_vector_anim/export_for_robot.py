"""
export_for_robot.py — Blender port of ankimaya/export_for_robot.py

Pure-Python conversion functions are copied verbatim (Python 2→3).
Maya API calls (cmds.file, cmds.fileDialog2, mel.eval) are replaced by
Blender equivalents or removed (export path comes from scene property).

Public interface:
    get_lift_height_from_angle(angle_deg) → mm
    get_lift_angle_from_height(height_mm) → degrees
    enforce_head_angle_limits(angle_deg) → angle_deg
    get_head_angle_keyframe_json(angle, trigger_ms, duration_ms) → dict
    export_robot_anim(context, export_path=None) → list of written file paths
"""

import os
import copy
import json
import tarfile
import tempfile

import bpy

from .robot_config import (
    LIFT_HEIGHT_MIN_ROBOT_MM, LIFT_HEIGHT_MAX_ROBOT_MM,
)
from . import bone_manager, clip_manager, anim_data_manager as adm_mod
from . import json_exporter as je
from .robot_data import TRIGGER_TIME_KEY, DURATION_TIME_KEY

# ── Head angle limits (from ankiutils/head_angle_config.py) ──────────────────
MIN_HEAD_ANGLE_DEG = -22.0
MAX_HEAD_ANGLE_DEG =  25.0

# ── Lift rig geometry (from Maya rig spec) ────────────────────────────────────
LIFT_ANGLE_MIN_RIG_DEG = 0.0     # fully lowered → 32 mm
LIFT_ANGLE_MAX_RIG_DEG = -55.5   # fully raised  → 92 mm

# ── Timing (from anim_data_manager constants) ──────────────────────────────────
TIME_SCALE_HACK        = 0.99
FLOAT_EQUALITY_TOLERANCE = 0.005

# ── Output file format ────────────────────────────────────────────────────────
OUTPUT_JSON_EXT    = ".json"
OUTPUT_PACKAGE_EXT = ".tar"
JSON_INDENT        = 2


# ── Lift conversion (slope-intercept form, ported verbatim) ──────────────────
def get_lift_angle_from_height(height_mm,
                                height_min=LIFT_HEIGHT_MIN_ROBOT_MM,
                                height_max=LIFT_HEIGHT_MAX_ROBOT_MM,
                                angle_min=LIFT_ANGLE_MIN_RIG_DEG,
                                angle_max=LIFT_ANGLE_MAX_RIG_DEG):
    """Convert lift height (mm) to rig rotation angle (degrees)."""
    slope = (height_min - height_max) / (angle_min - angle_max)
    intercept = height_min
    return (height_mm - intercept) / slope


def get_lift_height_from_angle(angle_deg,
                                height_min=LIFT_HEIGHT_MIN_ROBOT_MM,
                                height_max=LIFT_HEIGHT_MAX_ROBOT_MM,
                                angle_min=LIFT_ANGLE_MIN_RIG_DEG,
                                angle_max=LIFT_ANGLE_MAX_RIG_DEG):
    """Convert rig rotation angle (degrees) to lift height (mm)."""
    slope = (height_min - height_max) / (angle_min - angle_max)
    intercept = height_min
    return (slope * angle_deg) + intercept


# ── Head angle helpers (ported verbatim) ─────────────────────────────────────
def enforce_head_angle_limits(angle_deg):
    if angle_deg > MAX_HEAD_ANGLE_DEG:
        return MAX_HEAD_ANGLE_DEG
    if angle_deg < MIN_HEAD_ANGLE_DEG:
        return MIN_HEAD_ANGLE_DEG
    return angle_deg


def get_head_angle_keyframe_json(angle_deg, trigger_time_ms, duration_time_ms,
                                  angle_variability_deg=0):
    """Build a HeadAngleKeyFrame dict."""
    angle_deg = enforce_head_angle_limits(angle_deg)
    return {
        "angle_deg":            int(round(angle_deg)),
        "angleVariability_deg": angle_variability_deg,
        TRIGGER_TIME_KEY:       trigger_time_ms,
        DURATION_TIME_KEY:      duration_time_ms,
        "Name":                 "HeadAngleKeyFrame",
    }


# ── File writing helpers ──────────────────────────────────────────────────────
def _write_json(data, clip_name, export_path):
    """Write {clip_name: json_arr} to <export_path>/<clip_name>.json."""
    os.makedirs(export_path, exist_ok=True)
    json_path = os.path.join(export_path, clip_name + OUTPUT_JSON_EXT)
    payload = {clip_name: data}
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=JSON_INDENT)
    return json_path


def _write_tar(json_path, clip_name, export_path):
    """
    Pack the JSON file into a TAR archive at <export_path>/<clip_name>.tar.
    Mirrors Maya's export_robot_anim() tar creation.
    """
    tar_path = os.path.join(export_path, clip_name + OUTPUT_PACKAGE_EXT)
    with tarfile.open(tar_path, "w") as tf:
        tf.add(json_path, arcname=os.path.basename(json_path))
    return tar_path


# ── Main export entry point ───────────────────────────────────────────────────
def export_robot_anim(context=None, export_path=None, all_clips=True):
    """
    Export all defined AnimClips from the active scene to JSON + TAR files.

    Parameters
    ----------
    context : bpy.types.Context, optional
        Blender context (defaults to bpy.context).
    export_path : str, optional
        Override the export directory. If None, reads from
        scene.vector_anim.export_path.
    all_clips : bool
        If True, export all clips. If False, export only the selected clip.

    Returns
    -------
    list of str
        Paths of all files written (JSON and TAR).
    """
    if context is None:
        context = bpy.context
    scene = context.scene

    # Resolve export directory
    if export_path is None:
        export_path = clip_manager.get_export_path(scene)
    if not export_path:
        raise ValueError(
            "No export path set. Set it in the Vector Anim panel or "
            "pass export_path to export_robot_anim().")

    # Get the armature and action
    arm    = bone_manager.get_armature()
    action = bone_manager.get_action(arm)
    if arm is None or action is None:
        raise RuntimeError(
            "VectorRig armature not found or has no active Action. "
            "Make sure the armature is named '%s' and an Action is assigned."
            % bone_manager.ARMATURE_NAME)

    # Get clip list
    clips = clip_manager.get_clip_info(scene)
    if not clips:
        print("[export_for_robot] No clips defined — nothing to export.")
        return []

    files_written = []
    problems = []

    for clip_info in clips:
        clip_name  = clip_info["clip_name"]
        clip_start = clip_info["clip_start"]
        clip_end   = clip_info["clip_end"]

        print("[export_for_robot] Exporting clip '%s' (frames %.0f–%.0f)"
              % (clip_name, clip_start, clip_end))

        # Build animation data
        anim_mgr = adm_mod.AnimDataManager(
            arm, action, clip_start, clip_end)

        if anim_mgr.messages_for_user:
            problems.extend(anim_mgr.messages_for_user)

        # Build JSON
        clip = je.JsonAnimClip(clip_info, anim_mgr, problems)
        json_data = clip.build()

        if not json_data:
            print("  WARNING: clip '%s' produced no keyframes — skipped."
                  % clip_name)
            continue

        # Sort by trigger time (matches Maya behaviour)
        json_data = sorted(json_data,
                            key=lambda kf: kf.get(TRIGGER_TIME_KEY, 0))

        # Write files
        json_path = _write_json(json_data, clip_name, export_path)
        tar_path  = _write_tar(json_path, clip_name, export_path)
        files_written.extend([json_path, tar_path])
        print("  Wrote: %s" % json_path)
        print("  Wrote: %s" % tar_path)

    if problems:
        print("\n[export_for_robot] Warnings / notes:")
        for p in problems:
            print("  " + str(p))

    return files_written
