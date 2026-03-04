"""
clip_manager.py — Blender port of ankimaya/game_exporter.py

Replaces the Maya Game Exporter preset node (gameExporterPreset2) with
scene CollectionProperty entries managed via the Vector Anim panel.

Clip definitions are stored in bpy.context.scene.vector_anim.clips.
Each entry has: name (str), frame_start (int), frame_end (int).

If no clips are defined the entire scene timeline is exported under the
.blend filename — the same fallback behaviour as the Maya original.
"""

import os
import bpy


def strip_out_bad_chars(the_string, max_ordinal=128):
    """Remove non-ASCII characters from a clip name, matching Maya's behaviour."""
    new_string = "".join(c for c in the_string if ord(c) < max_ordinal)
    return new_string.strip()


def get_clip_info(scene=None):
    """
    Read clip definitions from scene.vector_anim.clips and return a list of
    clip dicts that match the format used by the Maya json_exporter:

        [{
            "clip_name"      : str,    # lowercase, ASCII-safe
            "clip_start"     : float,  # first frame
            "clip_end"       : float,  # last frame
            "face_keyframes" : None,   # populated later by anim_data_manager
        }, ...]

    Mirrors game_exporter.get_clip_info() — only non-empty clips with
    clip_start < clip_end are included.
    """
    if scene is None:
        scene = bpy.context.scene

    clip_info = []
    for item in scene.vector_anim.clips:
        name = strip_out_bad_chars(item.name).lower()
        if not name:
            continue
        if item.frame_start >= item.frame_end:
            continue
        clip_info.append({
            "clip_name":      name,
            "clip_start":     float(item.frame_start),
            "clip_end":       float(item.frame_end),
            "face_keyframes": None,
        })

    # Fallback: no clips defined → export full timeline as one clip.
    if not clip_info:
        blend_path  = bpy.data.filepath
        scene_name  = os.path.splitext(os.path.basename(blend_path))[0]
        scene_name  = strip_out_bad_chars(scene_name).lower() or "untitled"
        clip_info.append({
            "clip_name":      scene_name,
            "clip_start":     float(scene.frame_start),
            "clip_end":       float(scene.frame_end),
            "face_keyframes": None,
        })

    return clip_info


def get_num_clips(scene=None):
    """Return the number of clips currently defined (0 if none)."""
    if scene is None:
        scene = bpy.context.scene
    return len(scene.vector_anim.clips)


def get_export_path(scene=None):
    """
    Return the resolved export directory path.
    Handles Blender's '//' relative-path prefix.
    Returns None if nothing is set and the .blend file is unsaved.
    """
    if scene is None:
        scene = bpy.context.scene
    path = scene.vector_anim.export_path
    if path.startswith("//"):
        if not bpy.data.filepath:
            return None          # .blend is unsaved — can't resolve //
        path = bpy.path.abspath(path)
    return path or None


def add_clip(scene, name, frame_start, frame_end):
    """
    Programmatically add a clip entry (e.g. from a script or unit test).
    Mirrors game_exporter.add_anim_clip().
    """
    if scene is None:
        scene = bpy.context.scene
    item = scene.vector_anim.clips.add()
    item.name        = strip_out_bad_chars(name).lower()
    item.frame_start = int(frame_start)
    item.frame_end   = int(frame_end)
    return item
