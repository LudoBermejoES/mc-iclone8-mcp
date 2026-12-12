import os

import RLPy

from tools.common import frame_time, require_success
from tools.objects import find_by_name

_ACTIONS = {"image_layer": "EAPILoadMediaAction_IMAGELAYER", "plane": "EAPILoadMediaAction_PLANE", "billboard": "EAPILoadMediaAction_BILLBOARD", "background": "EAPILoadMediaAction_BACKGROUND"}


def _input_file(path):
    if not path or not os.path.isfile(path):
        raise ValueError("File not found: %s" % path)
    return path


def add_audio_to_object(args):
    """Load an audio file onto an object's timeline at a frame. Returns the clip length."""
    obj = find_by_name(args["object"])
    path = _input_file(args["path"])
    length = RLPy.RAudio.LoadAudioToObject(obj, path, frame_time(args.get("frame")), int(args.get("loop_count", 1)))
    return {"object": args["object"], "length": length}


def load_media(args):
    """Load an image or video file as an image layer, plane, billboard or background."""
    action = getattr(RLPy, _ACTIONS.get(args.get("action", ""), ""), None)
    if action is None:
        raise ValueError("action must be one of: %s" % ", ".join(_ACTIONS))
    path = _input_file(args["path"])
    require_success(RLPy.RVideo.LoadMediaToTarget(args["name"], path, action, float(args.get("target_height", 200.0))), "iClone could not load the media")
    return {"name": args["name"], "action": args["action"]}


def get_image_info(args):
    """Read the pixel size of an image file."""
    image = RLPy.RImage.CreateImage()
    require_success(image.LoadFile(_input_file(args["path"])), "iClone could not read the image")
    return {"width": image.GetWidth(), "height": image.GetHeight()}


def convert_image(args):
    """Load an image and save it to another path (format from the extension). Overwrites only with overwrite=true."""
    out = args["output"]
    if not os.path.isdir(os.path.dirname(os.path.abspath(out))):
        raise ValueError("Output folder does not exist: %s" % out)
    if os.path.exists(out) and not args.get("overwrite"):
        raise ValueError("Output exists; pass overwrite=true")
    image = RLPy.RImage.CreateImage()
    require_success(image.LoadFile(_input_file(args["path"])), "iClone could not read the image")
    require_success(image.SaveFile(out), "iClone could not save the image")
    return {"output": out}


def list_audio_input_devices(_args):
    """List the audio input (microphone) device names iClone sees. Does not record."""
    return {"devices": list(RLPy.RAudioRecorder().GetAvailableDevices())}


def register(registry):
    registry["add_audio_to_object"] = {"handler": add_audio_to_object, "main_thread": True, "description": "Load an audio file onto an object's timeline at a frame.", "inputSchema": {"type": "object", "properties": {"object": {"type": "string"}, "path": {"type": "string"}, "frame": {"type": "integer", "description": "Default: current frame."}, "loop_count": {"type": "integer", "description": "Default 1."}}, "required": ["object", "path"]}}
    registry["load_media"] = {"handler": load_media, "main_thread": True, "description": "Load an image or video file as an image layer, plane, billboard or background.", "inputSchema": {"type": "object", "properties": {"name": {"type": "string", "description": "Name for the new object."}, "path": {"type": "string"}, "action": {"type": "string", "enum": list(_ACTIONS)}, "target_height": {"type": "number", "description": "Default 200."}}, "required": ["name", "path", "action"]}}
    registry["get_image_info"] = {"handler": get_image_info, "main_thread": True, "description": "Read the pixel size of an image file.", "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}
    registry["convert_image"] = {"handler": convert_image, "main_thread": True, "description": "Load an image and save it under another path or format.", "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}, "output": {"type": "string"}, "overwrite": {"type": "boolean"}}, "required": ["path", "output"]}}
    registry["list_audio_input_devices"] = {"handler": list_audio_input_devices, "main_thread": True, "description": "List audio input device names. Does not record.", "inputSchema": {"type": "object", "properties": {}}}
