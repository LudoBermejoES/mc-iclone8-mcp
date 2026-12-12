"""Headshot: build a head from a photo or an OBJ."""
import os

import RLPy
from tools.avatar import enum_value, need_file
from tools.common import require_success


def create_head_from_photo(args):
    """Create a head from a photo with the Headshot plugin (mode Pro opens its dialog, Auto is automatic)."""
    if args.get("confirm") != "MAY_CRASH_ICLONE":
        raise ValueError("Headshot ended the iClone process on a photo without a face (smoke r4). Save the project, then pass confirm='MAY_CRASH_ICLONE'")
    path = need_file(args["photo_path"])
    option = RLPy.RHeadshotOption()
    option.eBodyType = enum_value("EHSBodyType", args.get("body_type", "Current"))
    for field, key in (("strSkin", "skin"), ("strScalp", "scalp"), ("strBread", "beard"), ("strFaceMask", "face_mask"),
                       ("strEyelidMask", "eyelid_mask"), ("strMouthMask", "mouth_mask"), ("strNeckMask", "neck_mask")):
        if args.get(key):
            setattr(option, field, args[key])
    option.bBaby = bool(args.get("baby", False))
    require_success(RLPy.RHeadshot.CreateHeadFromPhoto(path, enum_value("EHSMode", args.get("mode", "Auto")), option), "Headshot could not create the head")
    return {"status": "ok", "photo_path": path}


def import_head_from_obj(args):
    if args.get("confirm") != "MAY_CRASH_ICLONE":
        raise ValueError("Headshot can end the iClone process (smoke r4). Save the project, then pass confirm='MAY_CRASH_ICLONE'")
    path = need_file(args["obj_path"])
    if not path.lower().endswith(".obj"):
        raise ValueError("obj_path must be an .obj file")
    require_success(RLPy.RHeadshot.ImportHeadFromObj(path, enum_value("EHSBodyType", args.get("body_type", "Current")), enum_value("EHSLevel", args.get("level", "Zero")),
                                                     [], bool(args.get("neutral_neck", True))), "Headshot could not import the head")
    return {"status": "ok", "obj_path": path}


def register(registry):
    body = {"type": "string", "enum": ["Male", "Female", "Baby", "Neutral", "Current"]}
    s = {"type": "string"}
    registry["create_head_from_photo"] = {"handler": create_head_from_photo, "main_thread": True, "description": "Create a head from a photo with Headshot. Can crash iClone (a photo without a face did): needs confirm MAY_CRASH_ICLONE after saving. Optional skin/scalp/beard/mask texture paths.", "inputSchema": {"type": "object", "properties": {"confirm": {"type": "string", "enum": ["MAY_CRASH_ICLONE"]}, "photo_path": s, "mode": {"type": "string", "enum": ["Pro", "Auto"]}, "body_type": body, "baby": {"type": "boolean"}, "skin": s, "scalp": s, "beard": s, "face_mask": s, "eyelid_mask": s, "mouth_mask": s, "neck_mask": s}, "required": ["photo_path"]}}
    registry["import_head_from_obj"] = {"handler": import_head_from_obj, "main_thread": True, "description": "Import a head OBJ through Headshot onto a body type, at subdivision level Zero, One or Two. Can crash iClone: needs confirm MAY_CRASH_ICLONE after saving.", "inputSchema": {"type": "object", "properties": {"confirm": {"type": "string", "enum": ["MAY_CRASH_ICLONE"]}, "obj_path": s, "body_type": body, "level": {"type": "string", "enum": ["Zero", "One", "Two"]}, "neutral_neck": {"type": "boolean"}}, "required": ["obj_path"]}}
