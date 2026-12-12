"""Texture baking from a source object onto a destination object (RMeshTool)."""
import RLPy

from tools.objects import find_by_name
from tools.common import require_success

_SPACES = {"tangent": "EBakeNormalSpace_Tangent", "object": "EBakeNormalSpace_Object", "world": "EBakeNormalSpace_World"}
_MODES = {"legacy": "EBakeNormalMode_Legacy", "texture": "EBakeNormalMode_Texture", "high_to_low": "EBakeNormalMode_HighToLow"}
_DECISIONS = {"Proceed": "EBakeTexturePrecheckDecision_Proceed", "Confirm": "EBakeTexturePrecheckDecision_Confirm", "Reject": "EBakeTexturePrecheckDecision_Reject"}


def _option(args):
    option = RLPy.RBakeTextureOption()
    if "output_size" in args:
        option.uOutputSize = int(args["output_size"])
    if "bias_distance" in args:
        option.fBiasDist = float(args["bias_distance"])
    # SWIG wants its vector types here: a Python list raised TypeError (live check 2026-12-12).
    for key, attr, kind, cast in (("channels", "kChannels", RLPy.WStringVector, str), ("extend_channels", "kExtendChannels", RLPy.WStringVector, str),
                                  ("default_color", "kDefaultColor", RLPy.FloatVector, float)):
        if key in args:
            vector = kind()
            for item in args[key]:
                vector.append(cast(item))
            setattr(option, attr, vector)
    for key, table, attr in (("normal_space", _SPACES, "eNormalSpace"), ("normal_mode", _MODES, "eNormalMode")):
        if key in args:
            enum_name = table.get(str(args[key]).lower())
            if enum_name is None:
                raise ValueError("%s must be one of: %s" % (key, ", ".join(table)))
            setattr(option, attr, getattr(RLPy, enum_name))
    if "target_material" in args:
        option.strTargetMaterial = args["target_material"]
    if "body_mesh_name" in args:
        option.strBodyMeshName = args["body_mesh_name"]
    if "use_cage" in args:
        option.bUseCage = bool(args["use_cage"])
    if "cage_offset" in args:
        option.fCageOffset = float(args["cage_offset"])
    return option


def require_bake_target(args):
    # Live check 2026-12-12 (box -> ball): without channels and target_material the precheck fails (Reject);
    # with channels ["Diffuse"] and the destination's material it returns Proceed.
    if not args.get("channels") or not args.get("target_material"):
        raise ValueError("A bake needs channels (e.g. [\"Diffuse\"]) and target_material (the destination's material, see get_materials): iClone rejects it otherwise")


def _objects(args):
    return find_by_name(args["source_name"]), find_by_name(args["destination_name"])


def precheck_bake_texture(args):
    """Check whether a bake can proceed; reports the decision, whether the source has normal/bump maps and warnings."""
    require_bake_target(args)
    source, destination = _objects(args)
    status, result = RLPy.RMeshTool.PrecheckBakeTexture(source, destination, _option(args))
    require_success(status, "iClone could not run the bake precheck")
    decision = next((label for label, enum_name in _DECISIONS.items() if result.eDecision == getattr(RLPy, enum_name, None)), str(result.eDecision))
    return {"decision": decision, "has_source_normal": result.bHasSourceNormal, "has_source_bump": result.bHasSourceBump,
            "source_bump_will_be_discarded": bool(result.uWarnings & RLPy.BakeTexturePrecheckWarning_SourceBumpWillBeDiscarded)}


def bake_texture(args):
    """Bake texture channels of the source object onto the destination object's material."""
    if args.get("confirm") is not True:
        raise ValueError("Baking changes the destination's textures; run precheck_bake_texture first and pass confirm=true")
    require_bake_target(args)
    source, destination = _objects(args)
    option = _option(args)
    method = RLPy.RMeshTool.BakeTexturePerChannel if args.get("per_channel") else RLPy.RMeshTool.BakeTexture
    require_success(method(source, destination, option), "iClone could not bake the texture")
    return {"status": "ok", "source": args["source_name"], "destination": args["destination_name"], "per_channel": bool(args.get("per_channel"))}


_PROPS = {
    "source_name": {"type": "string", "description": "Object to bake from"},
    "destination_name": {"type": "string", "description": "Object to bake onto"},
    "output_size": {"type": "integer", "description": "Output texture size"},
    "bias_distance": {"type": "number"},
    "channels": {"type": "array", "items": {"type": "string"}, "description": "Names of the texture channels to bake"},
    "extend_channels": {"type": "array", "items": {"type": "string"}, "description": "Channels to extend (dilate) after baking"},
    "default_color": {"type": "array", "items": {"type": "number"}, "description": "Default bake color as RGB floats"},
    "normal_space": {"type": "string", "enum": list(_SPACES)},
    "normal_mode": {"type": "string", "enum": list(_MODES)},
    "target_material": {"type": "string", "description": "Material that receives the baked textures"},
    "body_mesh_name": {"type": "string"},
    "use_cage": {"type": "boolean"},
    "cage_offset": {"type": "number", "description": "Absolute cage offset in iClone units (1 unit = 1 cm)"},
}


def register(registry):
    registry["precheck_bake_texture"] = {"handler": precheck_bake_texture, "main_thread": True, "description": "Check whether a texture bake between two objects can proceed (decision Proceed, Confirm or Reject, source normal/bump presence, warnings). Needs channels (e.g. [\"Diffuse\"]) and target_material. Changes nothing.", "inputSchema": {"type": "object", "properties": dict(_PROPS), "required": ["source_name", "destination_name", "channels", "target_material"]}}
    registry["bake_texture"] = {"handler": bake_texture, "main_thread": True, "description": "Bake texture channels from a source object onto a destination object. Modifies the destination; needs confirm=true.", "inputSchema": {"type": "object", "properties": dict(_PROPS, per_channel={"type": "boolean", "description": "Bake channel by channel, reusing one object export"}, confirm={"type": "boolean"}), "required": ["source_name", "destination_name", "confirm"]}}
