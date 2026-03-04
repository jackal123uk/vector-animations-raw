"""
bl_vector_anim — Blender add-on for Vector robot animation export.

Replaces the Maya/AnkiMenu workflow. Animators work in a standard Blender
scene with the VectorRig armature; this add-on exports the keyframed bones
to the same JSON/TAR format the robot reads directly.

Install:  Edit → Preferences → Add-ons → Install → select the bl_vector_anim/ folder.
Panel:    View3D sidebar (N) → "Vector" tab.
"""

bl_info = {
    "name":        "Vector Anim",
    "author":      "DDL / Vector animation team",
    "version":     (1, 0, 0),
    "blender":     (3, 6, 0),
    "location":    "View3D › Sidebar › Vector",
    "description": "Export Vector robot animations to JSON/TAR for direct robot playback.",
    "category":    "Animation",
    "doc_url":     "",
}

import bpy
from bpy.props import (StringProperty, IntProperty,
                       CollectionProperty, PointerProperty)
from bpy.types import PropertyGroup

# ── Sub-module imports ────────────────────────────────────────────────────────
# These are deferred so that Blender can still register the add-on even if a
# sub-module has a syntax error during development.
from . import operators, panels


# ── Scene property types ──────────────────────────────────────────────────────
class VectorAnimClipItem(PropertyGroup):
    """One AnimClip entry — mirrors a row in Maya's Game Exporter."""
    # 'name' is inherited from PropertyGroup and shown in the UIList.
    frame_start: IntProperty(
        name="Start",
        description="First frame of this clip (inclusive)",
        default=0, min=0)
    frame_end: IntProperty(
        name="End",
        description="Last frame of this clip (inclusive)",
        default=30, min=1)


class VectorAnimSceneProperties(PropertyGroup):
    """All per-scene Vector Anim settings, stored on bpy.context.scene.vector_anim."""
    clips: CollectionProperty(
        type=VectorAnimClipItem,
        name="Animation Clips",
        description="List of named AnimClips to export (replaces Maya Game Exporter)")
    active_clip_index: IntProperty(
        name="Active Clip",
        default=0)
    export_path: StringProperty(
        name="Export Path",
        description="Directory where JSON and TAR files are written. "
                    "Use // for a path relative to the .blend file.",
        subtype="DIR_PATH",
        default="//")


# ── Registration ──────────────────────────────────────────────────────────────
CLASSES = [
    VectorAnimClipItem,
    VectorAnimSceneProperties,
    operators.VECTOR_OT_add_clip,
    operators.VECTOR_OT_remove_clip,
    operators.VECTOR_OT_move_clip,
    operators.VECTOR_OT_export_anim,
    panels.VIEW3D_UL_VectorClips,
    panels.VIEW3D_PT_VectorAnim,
]


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.vector_anim = PointerProperty(type=VectorAnimSceneProperties)
    print("[Vector Anim] Add-on registered.")


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
    del bpy.types.Scene.vector_anim
    print("[Vector Anim] Add-on unregistered.")
