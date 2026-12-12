"""Sky and visual settings: image-based lighting, ambient color, sky visibility."""
import os

import RLPy

from tools.common import current_time, require_success


def _sky():
    skies = RLPy.RScene.FindObjects(RLPy.EObjectType_Sky)
    if not skies:
        raise ValueError("No sky object in the scene")
    return skies[0]


def _visual():
    return RLPy.RGlobal.GetVisualSettingComponent()


def get_environment(args):
    """IBL, ambient color and sky visibility."""
    visual = _visual()
    color = visual.GetAmbientColor()
    data = {"ibl_enabled": visual.IsIBLEnable(), "ibl_sync_sky_image": visual.IsIBLSyncSkyImage(), "ibl_sync_sky_orientation": visual.IsIBLSyncSkyOrientation(), "ambient_color": {"r": color.R(), "g": color.G(), "b": color.B()}}
    skies = RLPy.RScene.FindObjects(RLPy.EObjectType_Sky)
    data["sky_visible"] = skies[0].IsVisible(current_time()) if skies else None
    return data


def set_environment(args):
    """Change IBL, ambient color and sky visibility (sky visibility is keyed at the current time)."""
    visual = _visual()
    if "ibl_enabled" in args:
        require_success(visual.SetIBLEnable(bool(args["ibl_enabled"])), "iClone could not change IBL")
    if "ibl_image_path" in args:
        path = os.path.abspath(args["ibl_image_path"])
        if not os.path.isfile(path):
            raise FileNotFoundError("IBL image not found: %s" % path)
        require_success(visual.LoadIBLImage(path), "iClone could not load the IBL image")
    if "ibl_sync_sky_image" in args:
        require_success(visual.SetIBLSyncSkyImage(bool(args["ibl_sync_sky_image"])), "iClone could not change IBL sky image sync")
    if "ibl_sync_sky_orientation" in args:
        require_success(visual.SetIBLSyncSkyOrientation(bool(args["ibl_sync_sky_orientation"])), "iClone could not change IBL sky orientation sync")
    if "ambient_color" in args:
        c = args["ambient_color"]
        require_success(visual.SetAmbientColor(RLPy.RRgb(c.get("r", 0), c.get("g", 0), c.get("b", 0))), "iClone could not set the ambient color")
    if "sky_visible" in args:
        require_success(_sky().SetVisible(current_time(), bool(args["sky_visible"])), "iClone could not change sky visibility")
    return get_environment({})


def save_ibl_image(args):
    """Save the current IBL image to a file (the output folder must exist)."""
    path = os.path.abspath(args["file_path"])
    if not os.path.isdir(os.path.dirname(path)):
        raise ValueError("Output folder not found: %s" % os.path.dirname(path))
    require_success(_visual().SaveIBLImage(path), "iClone could not save the IBL image")
    # iClone swaps the extension for .rlPreviewImage (PNG data); move it to the requested path
    written = os.path.splitext(path)[0] + ".rlPreviewImage"
    if not os.path.isfile(path) and os.path.isfile(written):
        os.replace(written, path)
    if not os.path.isfile(path):
        raise RuntimeError("iClone reported success but wrote no file at %s" % path)
    return {"status": "ok", "file_path": path}


def register(registry):
    rgb = {"type": "object", "properties": {"r": {"type": "number"}, "g": {"type": "number"}, "b": {"type": "number"}}}
    registry["get_environment"] = {"handler": get_environment, "main_thread": True, "description": "Read the project's IBL settings, ambient color and sky visibility.", "inputSchema": {"type": "object", "properties": {}}}
    registry["set_environment"] = {"handler": set_environment, "main_thread": True, "description": "Change IBL (enable, image file, sky sync), the ambient color and the sky visibility.", "inputSchema": {"type": "object", "properties": {"ibl_enabled": {"type": "boolean"}, "ibl_image_path": {"type": "string"}, "ibl_sync_sky_image": {"type": "boolean"}, "ibl_sync_sky_orientation": {"type": "boolean"}, "ambient_color": rgb, "sky_visible": {"type": "boolean"}}}}
    registry["save_ibl_image"] = {"handler": save_ibl_image, "main_thread": True, "description": "Save the current IBL image to a file.", "inputSchema": {"type": "object", "properties": {"file_path": {"type": "string"}}, "required": ["file_path"]}}
