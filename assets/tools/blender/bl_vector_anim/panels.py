"""
panels.py — Blender sidebar UI for the Vector Anim add-on.

Appears in View3D → Sidebar (N) → "Vector" tab.

Replaces:
    Maya AnkiMenu      → Export section
    Maya Game Exporter → Clip list
    Maya shelf buttons → (Phase 4 — stubbed here for discoverability)

Layout
──────
┌─ VECTOR ANIM ───────────────────────────────────────────────┐
│ ▸ Export Path  [//exports/  ] [📂]                           │
│                                                              │
│ ▼ Animation Clips                                            │
│   ┌─────────────────────────────┐  [+] [-] [↑] [↓]         │
│   │ anim_idle_01      0 → 30   │                            │
│   │ anim_wave_01      31 → 60  │                            │
│   └─────────────────────────────┘                            │
│   Name  [anim_idle_01              ]                         │
│   Start [  0]   End [ 30]                                    │
│                                                              │
│   [ Export to Robot JSON ]                                   │
│                                                              │
│ ▼ Quick Tools  (Phase 4 — coming soon)                       │
│   Face Cam | Mirror Eyes | Reset Ctrls                       │
└──────────────────────────────────────────────────────────────┘
"""

import bpy
from bpy.types import UIList, Panel


# ── Clip list UIList ──────────────────────────────────────────────────────────
class VIEW3D_UL_VectorClips(UIList):
    """One row per AnimClip in the clip list."""
    bl_idname = "VIEW3D_UL_VectorClips"

    def draw_item(self, context, layout, data, item, icon,
                  active_data, active_prop, index):
        if self.layout_type in {"DEFAULT", "COMPACT"}:
            row = layout.row(align=True)
            row.prop(item, "name", text="", emboss=False, icon="ACTION")
            # Show frame range in a compact read-only style
            sub = row.row(align=True)
            sub.alignment = "RIGHT"
            sub.label(text="%d – %d" % (item.frame_start, item.frame_end))
        elif self.layout_type == "GRID":
            layout.alignment = "CENTER"
            layout.label(text=item.name, icon="ACTION")


# ── Main panel ────────────────────────────────────────────────────────────────
class VIEW3D_PT_VectorAnim(Panel):
    """Vector Anim — main sidebar panel."""
    bl_label      = "Vector Anim"
    bl_idname     = "VIEW3D_PT_VectorAnim"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category   = "Vector"

    def draw(self, context):
        layout = context.layout
        va     = context.scene.vector_anim

        # ── Export path ───────────────────────────────────────────────────────
        box = layout.box()
        box.label(text="Export Path", icon="FILE_FOLDER")
        row = box.row(align=True)
        row.prop(va, "export_path", text="")

        # ── Clip list ─────────────────────────────────────────────────────────
        layout.separator()
        layout.label(text="Animation Clips", icon="NLA")

        row = layout.row()
        col = row.column()
        col.template_list(
            "VIEW3D_UL_VectorClips", "",
            va, "clips",
            va, "active_clip_index",
            rows=4)

        # Add / Remove / Move buttons
        col2 = row.column(align=True)
        col2.operator("vector.add_clip",    icon="ADD",    text="")
        col2.operator("vector.remove_clip", icon="REMOVE", text="")
        col2.separator()
        op = col2.operator("vector.move_clip", icon="TRIA_UP",   text="")
        op.direction = "UP"
        op = col2.operator("vector.move_clip", icon="TRIA_DOWN", text="")
        op.direction = "DOWN"

        # Selected clip detail editor
        if va.clips and 0 <= va.active_clip_index < len(va.clips):
            active = va.clips[va.active_clip_index]
            box2 = layout.box()
            box2.prop(active, "name",        text="Name")
            row2 = box2.row(align=True)
            row2.prop(active, "frame_start", text="Start")
            row2.prop(active, "frame_end",   text="End")

        # ── Export button ─────────────────────────────────────────────────────
        layout.separator()
        row = layout.row()
        row.scale_y = 1.6
        row.operator("vector.export_anim",
                     text="Export to Robot JSON",
                     icon="EXPORT")

        # Armature status indicator
        layout.separator()
        _draw_armature_status(layout, context)

        # ── Quick Tools (Phase 4 stubs) ────────────────────────────────────────
        layout.separator()
        box3 = layout.box()
        col3 = box3.column(align=True)
        col3.label(text="Quick Tools (Phase 4)", icon="TOOL_SETTINGS")
        row3 = col3.row(align=True)
        row3.enabled = False   # grayed out until Phase 4
        row3.operator("vector.face_cam",    text="Face Cam",    icon="CAMERA_DATA")
        row3.operator("vector.mirror_eyes", text="Mirror Eyes", icon="MOD_MIRROR")
        col3.operator("vector.reset_ctrls", text="Reset Controllers", icon="LOOP_BACK")


# ── Helpers ───────────────────────────────────────────────────────────────────
def _draw_armature_status(layout, context):
    """Show a green/red indicator for VectorRig + active Action."""
    from . import bone_manager

    arm    = bone_manager.get_armature()
    action = bone_manager.get_action(arm)

    col = layout.column(align=True)
    if arm is None:
        col.label(text="⚠ VectorRig not found",  icon="ERROR")
    else:
        col.label(text="✔ VectorRig: " + arm.name, icon="ARMATURE_DATA")

    if action is None:
        col.label(text="⚠ No active Action",     icon="ERROR")
    else:
        col.label(text="✔ Action: " + action.name, icon="ACTION")
