"""
operators.py — Blender operators for the Vector Anim add-on.

Operators are the "commands" Blender calls when a button is pressed.

VECTOR_OT_export_anim  — main export (JSON + TAR)
VECTOR_OT_add_clip     — add a clip entry to the list
VECTOR_OT_remove_clip  — remove the selected clip entry
VECTOR_OT_move_clip    — move an entry up or down in the list
"""

import bpy
from bpy.props import EnumProperty


class VECTOR_OT_export_anim(bpy.types.Operator):
    """Export all Vector AnimClips to JSON + TAR for the robot"""
    bl_idname  = "vector.export_anim"
    bl_label   = "Export to Robot JSON"
    bl_options = {"REGISTER"}

    def execute(self, context):
        from . import export_for_robot
        try:
            files = export_for_robot.export_robot_anim(context)
        except (ValueError, RuntimeError) as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}

        if not files:
            self.report({"WARNING"}, "No clips exported.")
            return {"FINISHED"}

        # Report just the JSON files (TAR files are implicit)
        json_files = [f for f in files if f.endswith(".json")]
        self.report(
            {"INFO"},
            "Exported %d clip(s): %s" % (len(json_files),
                                          ", ".join(json_files)))
        return {"FINISHED"}


class VECTOR_OT_add_clip(bpy.types.Operator):
    """Add a new AnimClip definition"""
    bl_idname  = "vector.add_clip"
    bl_label   = "Add Clip"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        va    = context.scene.vector_anim
        item  = va.clips.add()
        # Default name based on current count
        item.name        = "anim_new_clip_%02d" % len(va.clips)
        item.frame_start = context.scene.frame_start
        item.frame_end   = context.scene.frame_end
        va.active_clip_index = len(va.clips) - 1
        return {"FINISHED"}


class VECTOR_OT_remove_clip(bpy.types.Operator):
    """Remove the selected AnimClip definition"""
    bl_idname  = "vector.remove_clip"
    bl_label   = "Remove Clip"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return len(context.scene.vector_anim.clips) > 0

    def execute(self, context):
        va  = context.scene.vector_anim
        idx = va.active_clip_index
        va.clips.remove(idx)
        va.active_clip_index = max(0, idx - 1)
        return {"FINISHED"}


class VECTOR_OT_move_clip(bpy.types.Operator):
    """Move the selected clip up or down in the list"""
    bl_idname  = "vector.move_clip"
    bl_label   = "Move Clip"
    bl_options = {"REGISTER", "UNDO"}

    direction: EnumProperty(
        items=[("UP", "Up", ""), ("DOWN", "Down", "")],
        name="Direction")

    @classmethod
    def poll(cls, context):
        return len(context.scene.vector_anim.clips) > 1

    def execute(self, context):
        va    = context.scene.vector_anim
        idx   = va.active_clip_index
        count = len(va.clips)
        if self.direction == "UP" and idx > 0:
            va.clips.move(idx, idx - 1)
            va.active_clip_index = idx - 1
        elif self.direction == "DOWN" and idx < count - 1:
            va.clips.move(idx, idx + 1)
            va.active_clip_index = idx + 1
        return {"FINISHED"}
