"""Blender-only helper invoked by model_preview.py for a single static GLB export."""

import sys
from pathlib import Path

CAMERA_NAME = "RalphyActiveCamera"


def _invisible_surface(material) -> bool:
    """Avoid opaque fallback geometry for fog containers and transparent-only shadow planes."""
    if not material or not material.node_tree:
        return False
    outputs = [node for node in material.node_tree.nodes if node.type == "OUTPUT_MATERIAL" and node.is_active_output]
    for node in outputs:
        surface = node.inputs["Surface"]
        if surface.is_linked:
            if not surface.links or surface.links[0].from_node.type != "BSDF_TRANSPARENT":
                return False
        elif not node.inputs["Volume"].is_linked:
            return False
    return bool(outputs)


def _prepare_scene(bpy, *, include_camera: bool) -> bool:
    scene = bpy.context.scene
    active = scene.camera if include_camera else None
    # Copy the evaluated shot to a standalone camera, preserving constraints and parenting at the saved frame.
    if active and active.data.type in ("PERSP", "ORTHO"):
        evaluated = active.evaluated_get(bpy.context.evaluated_depsgraph_get())
        matrix = evaluated.matrix_world.copy()
        data = evaluated.data.copy()
        data.animation_data_clear()
        data.name = CAMERA_NAME
    else:
        data = None
    for obj in bpy.context.visible_objects:
        if obj.type == "CAMERA" or (obj.type == "MESH" and obj.material_slots
                                    and all(_invisible_surface(slot.material) for slot in obj.material_slots)):
            obj.hide_set(True)
    if data is not None:
        camera = bpy.data.objects.new(CAMERA_NAME, data)
        scene.collection.objects.link(camera)
        camera.matrix_world = matrix
        scene.camera = camera
    bpy.context.view_layer.update()
    return data is not None


def _load(bpy, source: Path) -> None:
    wm = bpy.ops.wm
    ext = source.suffix.lower()
    if ext == ".blend":
        result = wm.open_mainfile(filepath=str(source), load_ui=False, use_scripts=False)
    else:
        wm.read_factory_settings(use_empty=True)
        options = {"filepath": str(source)}
        if ext == ".fbx":
            result = wm.fbx_import(**options) if hasattr(wm, "fbx_import") else bpy.ops.import_scene.fbx(**options)
        elif ext in (".obj", ".stl", ".ply"):
            result = getattr(wm, ext[1:] + "_import")(**options)
        elif ext in (".usd", ".usda", ".usdc", ".usdz"):
            result = wm.usd_import(**options, import_textures_mode="IMPORT_PACK")
        elif ext == ".abc":
            result = wm.alembic_import(**options, as_background_job=False)
        else:
            raise ValueError("Unsupported model type")
    if "FINISHED" not in result:
        raise RuntimeError("Blender could not load the scene")


def main() -> None:
    import bpy

    source, output = map(Path, sys.argv[sys.argv.index("--") + 1:])
    _load(bpy, source)
    camera = _prepare_scene(bpy, include_camera=source.suffix.lower() == ".blend")
    # Keep the saved frame and transforms. The panel provides lighting and a free orbit camera.
    result = bpy.ops.export_scene.gltf(
        filepath=str(output), export_format="GLB", check_existing=False,
        use_active_scene=True, use_visible=True, export_apply=True,
        export_animations=False, export_current_frame=True, export_rest_position_armature=False,
        export_cameras=camera, export_lights=False, export_extras=False, will_save_settings=False,
    )
    if "FINISHED" not in result:
        raise RuntimeError("Blender could not export the scene")


if __name__ == "__main__":
    main()
