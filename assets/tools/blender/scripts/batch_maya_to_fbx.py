#!/usr/bin/env python
"""batch_maya_to_fbx.py — Headless mayapy script to batch-export all Vector .ma
animation scenes to FBX format while the Maya license is still available.

Run from the repo root with:
    mayapy assets/tools/blender/scripts/batch_maya_to_fbx.py [--input PATH] [--output PATH]

Or via the existing shell wrapper pattern:
    PYTHONPATH=assets/tools/pylibs mayapy batch_maya_to_fbx.py

Defaults:
    --input   assets/scenes/anim       (relative to repo root)
    --output  assets/scenes/anim_fbx   (same sub-directory structure)

Each .ma file is opened, its full timeline baked to keyframes, then exported as
FBX 2018. References (the Victor rig) are loaded automatically. The output FBX
preserves the original sub-directory layout so that batch_fbx_to_blend.py can
mirror it into Blender files.
"""

import sys
import os
import argparse
import glob

# ── Maya standalone init ──────────────────────────────────────────────────────
try:
    import maya.standalone
    maya.standalone.initialize(name="python")
except RuntimeError:
    pass  # Already initialised when running inside interactive Maya

from maya import cmds, mel

# ── Constants ─────────────────────────────────────────────────────────────────
MAYA_EXT    = ".ma"
FBX_PLUGIN  = "fbxmaya"
FBX_VERSION = "FBX201800"

# Repo root = four levels up from this file:
#   blender/scripts/batch_maya_to_fbx.py  →  tools/blender/scripts/
#   ../../../.. = repo root
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(_THIS_DIR, "..", "..", "..", ".."))

DEFAULT_INPUT  = os.path.join(REPO_ROOT, "assets", "scenes", "anim")
DEFAULT_OUTPUT = os.path.join(REPO_ROOT, "assets", "scenes", "anim_fbx")


# ── Helpers ───────────────────────────────────────────────────────────────────
def ensure_fbx_plugin():
    if not cmds.pluginInfo(FBX_PLUGIN, query=True, loaded=True):
        cmds.loadPlugin(FBX_PLUGIN)
        print("[batch_maya_to_fbx] Loaded FBX plugin.")


def get_maya_files(input_dir):
    """Recursively find all .ma files under input_dir."""
    pattern = os.path.join(input_dir, "**", "*.ma")
    # Python 2 mayapy does not support recursive=True in glob.glob,
    # so use os.walk instead.
    found = []
    for root, _dirs, files in os.walk(input_dir):
        for f in files:
            if f.endswith(MAYA_EXT):
                found.append(os.path.join(root, f))
    return sorted(found)


def make_output_path(input_file, input_dir, output_dir):
    """Mirror the sub-directory of input_file into output_dir, swapping .ma → .fbx."""
    rel     = os.path.relpath(input_file, input_dir)
    fbx_rel = os.path.splitext(rel)[0] + ".fbx"
    return os.path.join(output_dir, fbx_rel)


def configure_fbx_export(frame_start, frame_end):
    """Set FBX export options: bake animation, no cameras/lights, Y-up."""
    mel.eval("FBXResetExport")
    mel.eval("FBXExportBakeComplexAnimation -v true")
    mel.eval("FBXExportBakeComplexStart      -v %d" % int(frame_start))
    mel.eval("FBXExportBakeComplexEnd        -v %d" % int(frame_end))
    mel.eval("FBXExportBakeComplexStep       -v 1")
    mel.eval("FBXExportSkins                 -v true")
    mel.eval("FBXExportShapes                -v true")
    mel.eval("FBXExportConstraints           -v false")
    mel.eval("FBXExportCameras               -v false")
    mel.eval("FBXExportLights                -v false")
    mel.eval("FBXExportInputConnections      -v false")
    mel.eval("FBXExportUpAxis y")
    mel.eval("FBXExportFileVersion           -v %s" % FBX_VERSION)
    mel.eval("FBXExportInAscii               -v false")


# ── Per-file export ───────────────────────────────────────────────────────────
def export_scene_to_fbx(maya_file, fbx_file):
    """
    Open maya_file (loading all references), bake animation, write fbx_file.
    Returns True on success.
    """
    print("[batch_maya_to_fbx] Opening: %s" % maya_file)
    try:
        cmds.file(maya_file, open=True, force=True,
                  ignoreVersion=True, loadReferenceDepth="all")
    except Exception as exc:
        print("  ERROR opening file: %s" % exc)
        return False

    frame_start = cmds.playbackOptions(query=True, min=True)
    frame_end   = cmds.playbackOptions(query=True, max=True)

    configure_fbx_export(frame_start, frame_end)

    out_dir = os.path.dirname(fbx_file)
    if not os.path.exists(out_dir):
        os.makedirs(out_dir)

    try:
        # exportAll writes the entire scene (including referenced geometry).
        cmds.file(fbx_file, force=True, type="FBX export",
                  exportAll=True, preserveReferences=True)
        print("  -> %s  (frames %.0f–%.0f)" % (fbx_file, frame_start, frame_end))
        return True
    except Exception as exc:
        print("  ERROR exporting FBX: %s" % exc)
        return False


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(
        description="Batch-export Maya animation scenes (.ma) to FBX.")
    parser.add_argument(
        "--input",  default=DEFAULT_INPUT,
        help="Directory containing .ma files  (default: assets/scenes/anim)")
    parser.add_argument(
        "--output", default=DEFAULT_OUTPUT,
        help="Output directory for .fbx files (default: assets/scenes/anim_fbx)")
    parser.add_argument(
        "--skip-existing", action="store_true",
        help="Skip files whose .fbx already exists in the output directory")

    # mayapy passes the script path as argv[0] and may inject extra flags;
    # strip anything that looks like a mayapy internal argument.
    raw_args = [a for a in sys.argv[1:] if not a.endswith(".py")]
    args = parser.parse_args(raw_args)

    input_dir  = os.path.abspath(args.input)
    output_dir = os.path.abspath(args.output)

    if not os.path.isdir(input_dir):
        print("ERROR: Input directory not found: %s" % input_dir)
        sys.exit(1)

    print("=" * 60)
    print("Input  : %s" % input_dir)
    print("Output : %s" % output_dir)
    print("=" * 60)

    ensure_fbx_plugin()
    maya_files = get_maya_files(input_dir)
    print("Found %d .ma file(s)\n" % len(maya_files))

    success_count = 0
    skip_count    = 0
    fail_count    = 0
    failed_files  = []

    for maya_file in maya_files:
        fbx_file = make_output_path(maya_file, input_dir, output_dir)

        if args.skip_existing and os.path.isfile(fbx_file):
            print("[batch_maya_to_fbx] Skipping (exists): %s" % fbx_file)
            skip_count += 1
            continue

        if export_scene_to_fbx(maya_file, fbx_file):
            success_count += 1
        else:
            fail_count += 1
            failed_files.append(maya_file)

    print("\n" + ("=" * 60))
    print("Exported : %d" % success_count)
    print("Skipped  : %d" % skip_count)
    print("Failed   : %d" % fail_count)
    if failed_files:
        print("\nFailed files:")
        for f in failed_files:
            print("  " + f)
    print("=" * 60)

    if fail_count:
        sys.exit(1)


if __name__ == "__main__":
    main()
