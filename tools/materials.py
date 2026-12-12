import os
import math

import RLPy
from tools.common import current_time, require_success, require_unit_interval


def _find(name):
    obj = RLPy.RScene.FindObject(RLPy.EObjectType_Prop, name)
    if obj is None:
        obj = RLPy.RScene.FindObject(RLPy.EObjectType_Avatar, name)
    if obj is None:
        raise ValueError("Object not found: %s" % name)
    if not hasattr(obj, "GetMaterialComponent"):
        raise ValueError("Object has no material component: %s" % name)
    return obj


def _targets(obj):
    component = obj.GetMaterialComponent()
    targets = []
    for mesh_name in obj.GetMeshNames():
        for material_name in component.GetMaterialNames(mesh_name):
            targets.append((mesh_name, material_name))
    return component, targets


def _material_target(args):
    obj = _find(args["name"])
    component, targets = _targets(obj)
    index = args.get("material_index", 0)
    if index < 0 or index >= len(targets):
        raise ValueError("Material index not found: %s" % index)
    mesh_name, material_name = targets[index]
    return obj, component, index, mesh_name, material_name


def _current_key():
    key = RLPy.RKey()
    key.SetTime(current_time())
    if hasattr(RLPy, "ETransitionType_Step"):
        key.SetTransitionType(RLPy.ETransitionType_Step)
    return key


def get_materials(args):
    obj = _find(args["name"])
    component, targets = _targets(obj)
    materials = []
    for index, (mesh_name, material_name) in enumerate(targets):
        color = component.GetDiffuseColor(mesh_name, material_name)
        item = {"index": index, "mesh": mesh_name, "name": material_name, "diffuse": {"r": color.R(), "g": color.G(), "b": color.B()}}
        for label, method_name in (("ambient", "GetAmbientColor"), ("specular", "GetSpecularColor")):
            method = getattr(component, method_name, None)
            if method:
                try:
                    value = method(mesh_name, material_name)
                    item[label] = {"r": value.R(), "g": value.G(), "b": value.B()}
                except Exception:
                    item[label] = None
        for label, method_name in (("glossiness", "GetGlossinessWeight"), ("specular_weight", "GetSpecularWeight"), ("opacity", "GetOpacity"), ("self_illumination", "GetSelfIlluminationWeight")):
            method = getattr(component, method_name, None)
            if method:
                try:
                    item[label] = method(mesh_name, material_name)
                except Exception:
                    item[label] = None
        materials.append(item)
    return {"name": obj.GetName(), "materials": materials}


def set_material_color(args):
    obj, component, index, mesh_name, material_name = _material_target(args)
    color = args["color"]
    key = _current_key()
    rgb = RLPy.RRgb(color.get("r", 1.0), color.get("g", 1.0), color.get("b", 1.0))
    override_texture = args.get("override_diffuse_texture", True)
    if override_texture:
        result = component.AddTextureWeightKey(
            key, mesh_name, material_name, RLPy.EMaterialTextureChannel_Diffuse, 0.0
        )
        if result != RLPy.RStatus.Success:
            raise RuntimeError("iClone could not reduce diffuse texture contribution")
    result = component.AddDiffuseKey(key, mesh_name, material_name, rgb)
    if result != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not apply diffuse color")
    return {"status": "ok", "name": obj.GetName(), "material_index": index, "color": color, "override_diffuse_texture": override_texture}


_TEXTURE_CHANNELS = {
    "diffuse": "EMaterialTextureChannel_Diffuse",
    "metallic": "EMaterialTextureChannel_Metallic",
    "specular": "EMaterialTextureChannel_Specular",
    "glow": "EMaterialTextureChannel_Glow",
    "opacity": "EMaterialTextureChannel_Opacity",
    "bump": "EMaterialTextureChannel_Bump",
    "reflection": "EMaterialTextureChannel_Reflection",
    "ambient_occlusion": "EMaterialTextureChannel_AmbientOcclusion",
    "normal": "EMaterialTextureChannel_Normal",
    "roughness": "EMaterialTextureChannel_Roughness",
    "displacement": "EMaterialTextureChannel_Displacement",
    "refraction": "EMaterialTextureChannel_Refraction",
    "shininess": "EMaterialTextureChannel_Shininess",
    "diffuse_blend": "EMaterialTextureChannel_DiffuseBlend",
    "cube": "EMaterialTextureChannel_Cube",
    "vector_displacement": "EMaterialTextureChannel_VectorDisplacement",
}


def set_material_texture(args):
    """Load an image into one of the iClone material channels."""
    texture_path = os.path.abspath(args["texture_path"])
    if not os.path.isfile(texture_path):
        raise ValueError("Texture file not found: %s" % texture_path)
    channel_name = args.get("channel", "diffuse").lower()
    enum_name = _TEXTURE_CHANNELS.get(channel_name)
    if enum_name is None:
        raise ValueError("Unsupported channel. Use one of: %s" % ", ".join(sorted(_TEXTURE_CHANNELS)))
    channel = getattr(RLPy, enum_name, None)
    if channel is None:
        raise RuntimeError("This iClone installation does not expose material channel: %s" % channel_name)
    obj, component, index, mesh_name, material_name = _material_target(args)
    result = component.LoadImageToTexture(mesh_name, material_name, channel, texture_path)
    if result != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not load the texture into the %s channel" % channel_name)
    return {"status": "ok", "name": obj.GetName(), "material_index": index, "channel": channel_name, "texture_path": texture_path}


_MATERIAL_VALUE_METHODS = {
    "opacity": "AddOpacityKey",
    "glossiness": "AddGlossinessKey",
    "self_illumination": "AddSelfIlluminationKey",
    "specular": "AddSpecularKey",
    "reflection": "AddReflectionKey",
    "refraction": "AddRefractionKey",
}


def set_material_value(args):
    """Set an animatable scalar material property at the current timeline frame."""
    property_name = args["property"].lower()
    method_name = _MATERIAL_VALUE_METHODS.get(property_name)
    if method_name is None:
        raise ValueError("Unsupported property. Use one of: %s" % ", ".join(sorted(_MATERIAL_VALUE_METHODS)))
    value = float(args["value"])
    if value < 0.0 or value > 100.0:  # iClone stores these as percentages (opacity 100 = opaque), not 0-1
        raise ValueError("Material value must be between 0 and 100")
    obj, component, index, mesh_name, material_name = _material_target(args)
    method = getattr(component, method_name, None)
    if method is None:
        raise RuntimeError("This iClone installation does not expose: %s" % method_name)
    result = method(_current_key(), mesh_name, material_name, value)
    require_success(result, "iClone could not apply material %s" % property_name)
    return {"status": "ok", "name": obj.GetName(), "material_index": index, "property": property_name, "value": value}


def set_material_color_channel(args):
    obj, component, index, mesh_name, material_name = _material_target(args)
    channel = args.get("channel", "diffuse").lower()
    methods = {"ambient": "AddAmbientKey", "diffuse": "AddDiffuseKey", "specular": "AddSpecularKey"}
    method = getattr(component, methods.get(channel, ""), None)
    if method is None:
        raise ValueError("channel must be ambient, diffuse, or specular")
    color = args["color"]
    result = method(_current_key(), mesh_name, material_name, RLPy.RRgb(color.get("r", 1), color.get("g", 1), color.get("b", 1)))
    if result != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not set material color channel")
    return {"status": "ok", "name": obj.GetName(), "material_index": index, "channel": channel, "color": color}


def set_texture_weight(args):
    obj, component, index, mesh_name, material_name = _material_target(args)
    channel_name = args.get("channel", "diffuse").lower()
    enum_name = _TEXTURE_CHANNELS.get(channel_name)
    channel = getattr(RLPy, enum_name, None) if enum_name else None
    if channel is None:
        raise ValueError("Unsupported texture channel: %s" % channel_name)
    weight = float(args["weight"])
    weight = require_unit_interval(weight, "weight")
    result = component.AddTextureWeightKey(_current_key(), mesh_name, material_name, channel, weight)
    require_success(result, "iClone could not set texture weight")
    return {"status": "ok", "name": obj.GetName(), "material_index": index, "channel": channel_name, "weight": weight}


def set_uv_data(args):
    obj, component, index, mesh_name, material_name = _material_target(args)
    channel_name = args.get("channel", "diffuse").lower()
    enum_name = _TEXTURE_CHANNELS.get(channel_name)
    channel = getattr(RLPy, enum_name, None) if enum_name else None
    if channel is None:
        raise ValueError("Unsupported texture channel: %s" % channel_name)
    offset, tile = args.get("offset", {}), args.get("tile", {})
    uv_offset = RLPy.RVector2(offset.get("x", 0), offset.get("y", 0))
    uv_tile = RLPy.RVector2(tile.get("x", 1), tile.get("y", 1))
    rotate = math.radians(float(args.get("rotate_degrees", 0)))
    result = component.AddUvDataKey(_current_key(), mesh_name, material_name, channel, uv_offset, uv_tile, rotate)
    if result != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not set UV data")
    return {"status": "ok", "name": obj.GetName(), "material_index": index, "channel": channel_name, "offset": offset, "tile": tile, "rotate_degrees": float(args.get("rotate_degrees", 0))}


def load_video_texture(args):
    obj, component, index, mesh_name, material_name = _material_target(args)
    video_path = os.path.abspath(args["video_path"])
    if not os.path.isfile(video_path):
        raise FileNotFoundError("Video file not found: %s" % video_path)
    channel_name = args.get("channel", "diffuse").lower()
    enum_name = _TEXTURE_CHANNELS.get(channel_name)
    channel = getattr(RLPy, enum_name, None) if enum_name else None
    if channel is None:
        raise ValueError("Unsupported texture channel: %s" % channel_name)
    key = _current_key()
    result = component.LoadVideoToTexture(key, mesh_name, material_name, channel, video_path)
    if result != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not load video texture")
    if "volume" in args and hasattr(component, "AddVideoVolumeKey"):
        volume = float(args["volume"])
        if component.AddVideoVolumeKey(key, mesh_name, material_name, channel, volume, bool(args.get("mute", False))) != RLPy.RStatus.Success:
            raise RuntimeError("iClone could not set video texture volume")
    return {"status": "ok", "name": obj.GetName(), "material_index": index, "channel": channel_name, "video_path": video_path}


def set_material_attribute(args):
    obj, component, index, mesh_name, material_name = _material_target(args)
    method = getattr(component, "SetAttributeValue", None)
    if method is None:
        raise RuntimeError("This iClone installation does not expose SetAttributeValue")
    attribute = args["attribute"]
    if attribute not in ("TessellationLevel", "TessellationMultiplier", "TessellationThreshold"):
        raise ValueError("Unsupported attribute")
    result = method(mesh_name, material_name, attribute, float(args["value"]))
    if result != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not set material attribute")
    return {"status": "ok", "name": obj.GetName(), "material_index": index, "attribute": attribute, "value": float(args["value"])}


def _channel(args, key="channel"):
    name = args.get(key, "diffuse").lower()
    enum_name = _TEXTURE_CHANNELS.get(name)
    channel = getattr(RLPy, enum_name, None) if enum_name else None
    if channel is None:
        raise ValueError("Unsupported texture channel: %s. Use one of: %s" % (name, ", ".join(sorted(_TEXTURE_CHANNELS))))
    return name, channel


def _floats(values):
    vector = RLPy.FloatVector()
    for v in values:
        vector.push_back(float(v))
    return vector


def get_material_details(args):
    """Shader, flags, shader parameters and texture state of one material."""
    obj, component, index, mesh_name, material_name = _material_target(args)
    data = {"name": obj.GetName(), "material_index": index, "mesh": mesh_name, "material": material_name}
    for key, method_name in (("two_sided", "IsTwoSidedMaterial"), ("unique", "IsUnique"), ("shader", "GetShader"), ("reflection", "GetReflection"), ("reflection_enabled", "IsReflectionEnable"), ("refraction", "GetRefraction"), ("refraction_enabled", "IsRefractionEnable")):
        try:
            data[key] = getattr(component, method_name)(mesh_name, material_name)
        except Exception:
            data[key] = None
    for key, method_name in (("texture_weights", "GetTextureWeights"), ("shader_parameter_names", "GetShaderParameterNames"), ("shader_texture_names", "GetShaderTextureNames")):
        try:
            value = getattr(component, method_name)(mesh_name, material_name)
            data[key] = [v for v in value]
        except Exception:
            data[key] = None
    try:
        data["available_shaders"] = [v for v in component.GetShaderNames()]
    except Exception:
        data["available_shaders"] = None
    if args.get("shader_parameter"):
        try:
            data["shader_parameter_value"] = [v for v in component.GetShaderParameter(mesh_name, material_name, args["shader_parameter"])]
        except Exception:
            data["shader_parameter_value"] = None
    attributes = {}
    for attribute in ("TessellationLevel", "TessellationMultiplier", "TessellationThreshold"):
        try:
            attributes[attribute] = component.GetAttributeValue(mesh_name, material_name, attribute)
        except Exception:
            attributes[attribute] = None
    data["attributes"] = attributes
    channels = {}
    for label in sorted(_TEXTURE_CHANNELS):
        channel = getattr(RLPy, _TEXTURE_CHANNELS[label], None)
        if channel is None:
            continue
        try:
            channels[label] = bool(component.HasImage(mesh_name, material_name, channel))
        except Exception:
            channels[label] = None
    data["has_image"] = channels
    return data


def set_material_options(args):
    """Non-animated material settings: flags, shader, shader parameters, name, thresholds."""
    obj, component, index, mesh_name, material_name = _material_target(args)
    done = []
    if args.get("make_unique"):
        require_success(component.MakeUnique(mesh_name, material_name), "iClone could not make the material unique")
        done.append("make_unique")
    warnings = []
    if "two_sided" in args:
        require_success(component.SetTwoSidedMaterial(mesh_name, material_name, bool(args["two_sided"])), "iClone could not set two-sided")
        if bool(component.IsTwoSidedMaterial(mesh_name, material_name)) != bool(args["two_sided"]):
            # Live check 2026-12-12: Success, value unchanged on prop and avatar (hair, tongue) materials alike.
            raise RuntimeError("two_sided is not supported: iClone 8.77's SetTwoSidedMaterial returns Success and changes nothing "
                               "(it still reads %s). Applied before it: %s; nothing after it was applied" % (not args["two_sided"], done or "nothing"))
        done.append("two_sided")
    if "reflection_enabled" in args:
        require_success(component.SetReflectionEnable(mesh_name, material_name, bool(args["reflection_enabled"])), "iClone could not set reflection")
        done.append("reflection_enabled")
    if "refraction_enabled" in args:
        require_success(component.SetRefractionEnable(mesh_name, material_name, bool(args["refraction_enabled"])), "iClone could not set refraction")
        done.append("refraction_enabled")
    if "shader" in args:
        require_success(component.SetShader(mesh_name, material_name, args["shader"]), "iClone could not set shader %s" % args["shader"])
        done.append("shader")
    if "shader_parameter" in args:
        parameter = args["shader_parameter"]
        values = parameter["value"]
        values = values if isinstance(values, (list, tuple)) else [values]
        require_success(component.SetShaderParameter(mesh_name, material_name, parameter["name"], _floats(values)), "iClone could not set shader parameter %s" % parameter["name"])
        done.append("shader_parameter")
    if "shader_texture" in args:
        texture = args["shader_texture"]
        path = os.path.abspath(texture["path"])
        if not os.path.isfile(path):
            raise FileNotFoundError("Shader texture not found: %s" % path)
        require_success(component.LoadShaderTexture(mesh_name, material_name, texture["name"], path), "iClone could not load shader texture %s" % texture["name"])
        done.append("shader_texture")
    if "attribute" in args:
        attribute = args["attribute"]
        if attribute["name"] not in ("TessellationLevel", "TessellationMultiplier", "TessellationThreshold"):
            raise ValueError("Unsupported attribute")
        require_success(component.SetAttributeValue(mesh_name, material_name, attribute["name"], float(attribute["value"])), "iClone could not set attribute")
        done.append("attribute")
    if any(k in args for k in ("alpha_threshold", "shadow_threshold", "srgb_on_channels", "srgb_off_channels")):
        settings = RLPy.MaterialSettings()
        if "alpha_threshold" in args:
            settings.bAlphaThreashold = True
            settings.fAlphaThreshold = float(args["alpha_threshold"])
        if "shadow_threshold" in args:
            settings.fShadowThreshold = float(args["shadow_threshold"])
        for key, field in (("srgb_on_channels", "kSRbgOnChannels"), ("srgb_off_channels", "kSRbgOffChannels")):
            if key in args:
                channels = RLPy.EMaterialTextureChannelVector()  # SWIG wants its own vector type, not a Python list
                for c in args[key]:
                    channels.push_back(_channel({"channel": c})[1])
                setattr(settings, field, channels)
        require_success(component.SetMaterialSettings(settings, mesh_name, material_name), "iClone could not apply material settings")
        done.append("material_settings")
    if "new_name" in args:  # last: later calls would need the new name
        require_success(component.SetMaterialName(mesh_name, material_name, args["new_name"]), "iClone could not rename the material")
        done.append("new_name")
    result = {"status": "ok", "name": obj.GetName(), "material_index": index, "applied": done}
    if warnings:
        result["warnings"] = warnings
    return result


def set_material_image_color(args):
    """Adjust the hue/saturation/brightness/contrast and CMY of a channel image."""
    obj, component, index, mesh_name, material_name = _material_target(args)
    channel_name, channel = _channel(args)
    hsbc = args.get("hsbc", {})
    cmy = args.get("cmy", {})
    result = component.SetImageColor(mesh_name, material_name, channel, float(args.get("softness", 0)),
                                     RLPy.RVector4(hsbc.get("hue", 0), hsbc.get("saturation", 0), hsbc.get("brightness", 0), hsbc.get("contrast", 0)),
                                     RLPy.RVector3(cmy.get("c", 0), cmy.get("m", 0), cmy.get("y", 0)))
    require_success(result, "iClone could not set image color")
    return {"status": "ok", "name": obj.GetName(), "material_index": index, "channel": channel_name}


def get_material_image_color(args):
    obj, component, index, mesh_name, material_name = _material_target(args)
    channel_name, channel = _channel(args)
    return {"name": obj.GetName(), "material_index": index, "channel": channel_name, "values": [v for v in component.GetImageColor(mesh_name, material_name, channel)]}


def remove_material_texture(args):
    if args.get("confirm") is not True:
        raise ValueError("Removing a texture needs confirm=true")
    obj, component, index, mesh_name, material_name = _material_target(args)
    channel_name, channel = _channel(args)
    require_success(component.RemoveMaterialTexture(mesh_name, material_name, channel), "iClone could not remove the texture")
    return {"status": "ok", "name": obj.GetName(), "material_index": index, "channel": channel_name}


def remove_uv_data_key(args):
    obj, component, index, mesh_name, material_name = _material_target(args)
    channel_name, channel = _channel(args)
    require_success(component.RemoveUvDataKey(_current_key(), mesh_name, material_name, channel), "iClone could not remove the UV key")
    return {"status": "ok", "name": obj.GetName(), "material_index": index, "channel": channel_name}


def load_material_file(args):
    """Load an iClone material file (.iMtl) onto a material."""
    path = os.path.abspath(args["file_path"])
    if not os.path.isfile(path):
        raise FileNotFoundError("Material file not found: %s" % path)
    obj, component, index, mesh_name, material_name = _material_target(args)
    require_success(component.LoadMaterial(mesh_name, material_name, path), "iClone could not load the material file")
    return {"status": "ok", "name": obj.GetName(), "material_index": index, "file_path": path}


def copy_material(args):
    """Copy one material's settings onto another material (same or other object)."""
    if args.get("target_name") and args["target_name"] != args["name"]:
        # CopyMaterial runs on one RIMaterialComponent and names meshes of that component only (smoke r3: cross-object copy fails)
        raise ValueError("copy_material works inside one object: iClone has no cross-object material copy. Use the same name for target_name, or set the values with set_material_* / load_material_file")
    src_obj, src_component, src_index, src_mesh, src_material = _material_target(args)
    dst_args = {"name": args.get("target_name", args["name"]), "material_index": args.get("target_material_index", 0)}
    dst_obj, dst_component, dst_index, dst_mesh, dst_material = _material_target(dst_args)
    require_success(dst_component.CopyMaterial(src_mesh, src_material, dst_mesh, dst_material), "iClone could not copy the material")
    return {"status": "ok", "from": src_obj.GetName(), "to": dst_obj.GetName(), "material_index": dst_index}


def read_material_image(args):
    """Read a channel image: report its size and optionally save it to a file."""
    obj, component, index, mesh_name, material_name = _material_target(args)
    channel_name, channel = _channel(args)
    readback = component.ReadTextureImage(mesh_name, material_name, channel)
    data = {"name": obj.GetName(), "material_index": index, "channel": channel_name, "status": str(readback.eStatus), "width": readback.uWidth, "height": readback.uHeight}
    if args.get("save_path"):
        path = os.path.abspath(args["save_path"])
        if not os.path.isdir(os.path.dirname(path)):
            raise ValueError("Output folder not found: %s" % os.path.dirname(path))
        if readback.spImage is None:
            raise RuntimeError("The channel has no image to save")
        require_success(readback.spImage.SaveFile(path), "iClone could not save the image")
        data["saved"] = path
    return data


def merge_material_uv(args):
    """Merge the materials of the given meshes into one UV atlas (modifies the object)."""
    if args.get("confirm") is not True:
        raise ValueError("Merging material UVs modifies the object; pass confirm=true")
    obj = _find(args["name"])
    meshes = list(args["mesh_names"]) if args.get("mesh_names") else list(obj.GetMeshNames())
    formats = {"bmp": "EExportTextureFormat_Bmp", "jpeg": "EExportTextureFormat_Jpeg", "tga": "EExportTextureFormat_Tga", "png": "EExportTextureFormat_Png", "tif": "EExportTextureFormat_Tif"}
    fmt = getattr(RLPy, formats.get(args.get("format", "bmp").lower(), ""), None)
    if fmt is None:
        raise ValueError("format must be one of: %s" % ", ".join(sorted(formats)))
    component = obj.GetMaterialComponent()
    require_success(component.MergeMaterialUV(meshes, int(args.get("texture_size", 256)), fmt, int(args.get("gutter_size", 2))), "iClone could not merge the material UVs")
    return {"status": "ok", "name": obj.GetName(), "meshes": meshes}


def set_material_wrinkle(args):
    """Facial wrinkle setup of a skin material: rules, textures, masks, actions, weights, detail strength."""
    obj, component, index, mesh_name, material_name = _material_target(args)
    done = []
    if "rule" in args:
        r = args["rule"]
        require_success(component.SetWrinkleRule(mesh_name, material_name, r["relate_name"], int(r.get("mask_value_index", 0)), int(r.get("mask_texture_index", 0)), r.get("mask_channel", "R"), float(r.get("weight", 1.0))), "iClone could not set the wrinkle rule")
        done.append("rule")
    if "action" in args:
        a = args["action"]
        require_success(component.SetWrinkleActionToRule(mesh_name, material_name, a["action_name"], a["rule_name"], str(a.get("range_min", "0")), str(a.get("range_max", "100"))), "iClone could not set the wrinkle action")
        done.append("action")
    for key, method_name, fields in (("textures", "SetWrinkleTextureFilePath", ("diffuse", "normal", "roughness")), ("mask", "SetWrinkleMaskFilePath", ("path",))):
        if key in args:
            value = args[key]
            paths = [os.path.abspath(value[f]) for f in fields]
            for path in paths:
                if not os.path.isfile(path):
                    raise FileNotFoundError("Wrinkle file not found: %s" % path)
            require_success(getattr(component, method_name)(mesh_name, material_name, *(paths + [int(value.get("index", 0))])), "iClone could not set wrinkle %s" % key)
            done.append(key)
    if "weight_key" in args:
        w = args["weight_key"]
        require_success(component.AddWrinkleWeightKey(_current_key(), mesh_name, material_name, int(w["rule_index"]), int(w["weight"])), "iClone could not add the wrinkle weight key")
        done.append("weight_key")
    if "detail_strength" in args:
        d = args["detail_strength"]
        part = getattr(RLPy, "EWrinkleFacePart_" + d["face_part"], None)
        if part is None:
            raise ValueError("Unknown face part: %s" % d["face_part"])
        if "layer" in d:
            layer = getattr(RLPy, "EWrinkleLayerType_" + d["layer"], None)
            if layer is None:
                raise ValueError("Unknown wrinkle layer: %s" % d["layer"])
            require_success(component.SetWrinkleDetailParameters(part, layer, float(d["strength"])), "iClone could not set wrinkle detail")
        else:
            require_success(component.SetWrinkleDetailStrength(part, float(d["strength"])), "iClone could not set wrinkle detail")
        done.append("detail_strength")
    return {"status": "ok", "name": obj.GetName(), "material_index": index, "applied": done}


def get_std_materials(args):
    """Standard materials of each mesh of an object (name, id, ambient, diffuse, sRGB per channel)."""
    obj = _find(args["name"])
    result = []
    for mesh in obj.GetMeshes():
        for material in mesh.GetStdMaterials():
            ambient, diffuse = material.GetAmbientColor(), material.GetDiffuseColor()
            item = {"mesh": mesh.GetName() if hasattr(mesh, "GetName") else None, "name": material.GetName(), "id": material.GetID(),
                    "ambient": {"r": ambient.R(), "g": ambient.G(), "b": ambient.B()}, "diffuse": {"r": diffuse.R(), "g": diffuse.G(), "b": diffuse.B()}, "srgb": {}}
            for label, enum_name in _TEXTURE_CHANNELS.items():
                channel = getattr(RLPy, enum_name, None)
                if channel is not None:
                    try:
                        item["srgb"][label] = material.IsUseSRGB(channel)
                    except Exception:
                        pass
            result.append(item)
    return {"name": obj.GetName(), "materials": result}


def set_std_material_srgb(args):
    obj = _find(args["name"])
    channel_name, channel = _channel(args)
    count = 0
    for mesh in obj.GetMeshes():
        for material in mesh.GetStdMaterials():
            if args.get("material") in (None, material.GetName()):
                require_success(material.SetUseSRGB(channel, bool(args["srgb"])), "iClone could not set sRGB")
                count += 1
    return {"status": "ok", "name": obj.GetName(), "channel": channel_name, "srgb": bool(args["srgb"]), "materials_changed": count}


_TARGET = {"name": {"type": "string", "description": "Prop or avatar name"}, "material_index": {"type": "integer", "description": "Material index from get_materials (default 0)"}}
_CH = {"type": "string", "description": "Texture channel: %s (default diffuse)" % ", ".join(sorted(_TEXTURE_CHANNELS))}
_RGB = {"type": "object", "properties": {"r": {"type": "number"}, "g": {"type": "number"}, "b": {"type": "number"}}}


def _tool(handler, description, properties=None, required=("name",), target=True):
    props = dict(_TARGET) if target else {}
    props.update(properties or {})
    return {"handler": handler, "main_thread": True, "description": description, "inputSchema": {"type": "object", "properties": props, "required": list(required)}}


def register(registry):
    registry["get_materials"] = {"handler": get_materials, "main_thread": True, "description": "List the materials of a prop or avatar with diffuse, ambient and specular colors, glossiness, specular weight, opacity and self illumination.", "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}
    registry["get_material_details"] = _tool(get_material_details, "Read one material's shader, two-sided/unique flags, reflection and refraction, texture weights, shader parameter and texture names, tessellation attributes, available shaders and which channels hold an image.", {"shader_parameter": {"type": "string", "description": "Optional shader parameter name whose value to read"}})
    registry["set_material_color"] = _tool(set_material_color, "Apply an RGB diffuse color (values 0 to 1) at the current time. By default it fades out the diffuse texture so the color is visible.", {"color": _RGB, "override_diffuse_texture": {"type": "boolean", "description": "Hide the diffuse texture (default true)"}}, ("name", "color"))
    registry["set_material_texture"] = _tool(set_material_texture, "Load a local image into a material texture channel.", {"channel": _CH, "texture_path": {"type": "string"}}, ("name", "texture_path"))
    registry["set_material_value"] = _tool(set_material_value, "Set an animatable scalar material value at the current time, in iClone's own 0 to 100 percent scale as get_materials returns it (opacity 100 = fully opaque): opacity, glossiness, self_illumination, specular (weight), reflection or refraction.", {"property": {"type": "string", "enum": sorted(_MATERIAL_VALUE_METHODS)}, "value": {"type": "number", "minimum": 0, "maximum": 100}}, ("name", "property", "value"))
    registry["set_material_color_channel"] = _tool(set_material_color_channel, "Set an ambient, diffuse or specular color at the current time.", {"channel": {"type": "string", "enum": ["ambient", "diffuse", "specular"]}, "color": _RGB}, ("name", "channel", "color"))
    registry["set_texture_weight"] = _tool(set_texture_weight, "Set the weight of a material texture channel (0 to 1) at the current time.", {"channel": _CH, "weight": {"type": "number", "minimum": 0, "maximum": 1}}, ("name", "weight"))
    registry["set_uv_data"] = _tool(set_uv_data, "Key the UV offset, tiling and rotation of a texture channel at the current time.", {"channel": _CH, "offset": {"type": "object", "properties": {"x": {"type": "number"}, "y": {"type": "number"}}}, "tile": {"type": "object", "properties": {"x": {"type": "number"}, "y": {"type": "number"}}}, "rotate_degrees": {"type": "number"}})
    registry["remove_uv_data_key"] = _tool(remove_uv_data_key, "Remove the UV key at the current time on a texture channel.", {"channel": _CH})
    registry["load_video_texture"] = _tool(load_video_texture, "Load a video into a texture channel and optionally set its volume.", {"channel": _CH, "video_path": {"type": "string"}, "volume": {"type": "number"}, "mute": {"type": "boolean"}}, ("name", "video_path"))
    registry["set_material_attribute"] = _tool(set_material_attribute, "Set a tessellation attribute of a material.", {"attribute": {"type": "string", "enum": ["TessellationLevel", "TessellationMultiplier", "TessellationThreshold"]}, "value": {"type": "number"}}, ("name", "attribute", "value"))
    registry["set_material_options"] = _tool(set_material_options, "Set non-animated material options. All fields are optional and applied in order: make_unique, two_sided (refused: iClone 8.77 ignores it), reflection_enabled, refraction_enabled, shader, shader_parameter, shader_texture, attribute, material settings (alpha/shadow thresholds, sRGB channels), then new_name.", {
        "make_unique": {"type": "boolean"}, "two_sided": {"type": "boolean"}, "reflection_enabled": {"type": "boolean"}, "refraction_enabled": {"type": "boolean"},
        "shader": {"type": "string", "description": "Shader name from get_material_details available_shaders"},
        "shader_parameter": {"type": "object", "properties": {"name": {"type": "string"}, "value": {"description": "Number or list of numbers"}}, "required": ["name", "value"]},
        "shader_texture": {"type": "object", "properties": {"name": {"type": "string"}, "path": {"type": "string"}}, "required": ["name", "path"]},
        "attribute": {"type": "object", "properties": {"name": {"type": "string"}, "value": {"type": "number"}}, "required": ["name", "value"]},
        "alpha_threshold": {"type": "number"}, "shadow_threshold": {"type": "number"},
        "srgb_on_channels": {"type": "array", "items": {"type": "string"}}, "srgb_off_channels": {"type": "array", "items": {"type": "string"}},
        "new_name": {"type": "string", "description": "Rename the material"}})
    registry["set_material_image_color"] = _tool(set_material_image_color, "Adjust the color of a channel image: hue, saturation, brightness, contrast (hsbc) and CMY offsets.", {"channel": _CH, "softness": {"type": "number"}, "hsbc": {"type": "object", "properties": {"hue": {"type": "number"}, "saturation": {"type": "number"}, "brightness": {"type": "number"}, "contrast": {"type": "number"}}}, "cmy": {"type": "object", "properties": {"c": {"type": "number"}, "m": {"type": "number"}, "y": {"type": "number"}}}})
    registry["get_material_image_color"] = _tool(get_material_image_color, "Read the color adjustment values of a channel image.", {"channel": _CH})
    registry["remove_material_texture"] = _tool(remove_material_texture, "Remove the texture of a channel. Needs confirm=true.", {"channel": _CH, "confirm": {"type": "boolean"}}, ("name", "channel", "confirm"))
    registry["load_material_file"] = _tool(load_material_file, "Load an iClone material file onto a material.", {"file_path": {"type": "string"}}, ("name", "file_path"))
    registry["copy_material"] = _tool(copy_material, "Copy a material's settings onto another material (target defaults to the same object, index 0).", {"target_name": {"type": "string"}, "target_material_index": {"type": "integer"}})
    registry["read_material_image"] = _tool(read_material_image, "Read a channel image: report its size and optionally save it to an image file.", {"channel": _CH, "save_path": {"type": "string", "description": "Optional output file; its folder must exist"}})
    registry["merge_material_uv"] = _tool(merge_material_uv, "Merge the materials of some meshes into one UV atlas. Modifies the object; needs confirm=true.", {"mesh_names": {"type": "array", "items": {"type": "string"}, "description": "Default: all meshes"}, "texture_size": {"type": "integer"}, "format": {"type": "string", "enum": ["bmp", "jpeg", "tga", "png", "tif"]}, "gutter_size": {"type": "integer"}, "confirm": {"type": "boolean"}}, ("name", "confirm"))
    registry["set_material_wrinkle"] = _tool(set_material_wrinkle, "Facial wrinkle setup on a skin material. Optional parts: rule, action, textures, mask, weight_key (current time), detail_strength (face_part such as Blink, Smile, Squint; optional layer AoCrease, Redness or NormalStrength).", {
        "rule": {"type": "object", "properties": {"relate_name": {"type": "string"}, "mask_value_index": {"type": "integer"}, "mask_texture_index": {"type": "integer"}, "mask_channel": {"type": "string"}, "weight": {"type": "number"}}, "required": ["relate_name"]},
        "action": {"type": "object", "properties": {"action_name": {"type": "string"}, "rule_name": {"type": "string"}, "range_min": {"type": "string"}, "range_max": {"type": "string"}}, "required": ["action_name", "rule_name"]},
        "textures": {"type": "object", "properties": {"diffuse": {"type": "string"}, "normal": {"type": "string"}, "roughness": {"type": "string"}, "index": {"type": "integer"}}, "required": ["diffuse", "normal", "roughness"]},
        "mask": {"type": "object", "properties": {"path": {"type": "string"}, "index": {"type": "integer"}}, "required": ["path"]},
        "weight_key": {"type": "object", "properties": {"rule_index": {"type": "integer"}, "weight": {"type": "integer"}}, "required": ["rule_index", "weight"]},
        "detail_strength": {"type": "object", "properties": {"face_part": {"type": "string"}, "layer": {"type": "string"}, "strength": {"type": "number"}}, "required": ["face_part", "strength"]}})
    registry["get_std_materials"] = _tool(get_std_materials, "List the standard materials of each mesh of an object with id, ambient/diffuse colors and sRGB use per channel.", target=False, properties={"name": {"type": "string"}})
    registry["set_std_material_srgb"] = _tool(set_std_material_srgb, "Turn sRGB on or off for a channel on the standard materials of an object (optionally one material by name).", {"channel": _CH, "srgb": {"type": "boolean"}, "material": {"type": "string"}}, ("name", "channel", "srgb"))
