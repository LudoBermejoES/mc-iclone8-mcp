"""Particle emitters (RIParticle) and PopcornFX effects (RIPopcornFXObject)."""
import RLPy
from tools.objects import find_by_name
from tools.common import require_success
from tools.scene_util import require_confirm, time_arg

_SAMPLERS = {n[len("EPopcornFxSamplerType_"):].lower(): getattr(RLPy, n) for n in dir(RLPy) if n.startswith("EPopcornFxSamplerType_")}


def _particle(name):
    obj = find_by_name(name)
    if not hasattr(obj, "SetEmit"):
        raise ValueError("%s is not a particle or PopcornFX object" % name)
    return obj


def get_particle_info(args):
    """Emit state of a particle object; for PopcornFX also loop, attributes and samplers."""
    obj = _particle(args["name"])
    info = {"name": obj.GetName(), "emitting": obj.GetEmit()}
    if hasattr(obj, "GetAttributeCount"):
        info["loop"] = obj.IsLoop()
        info["loop_interval"] = obj.GetLoopInterval()
        info["emit_key_count"] = obj.GetEmitKeyCount()
        info["attributes"] = [{"index": i, "name": obj.GetAttributeName(i), "value": list(obj.GetAttributeValue(i))}
                              for i in range(obj.GetAttributeCount())]
        info["samplers"] = {}
        for key, sampler_type in _SAMPLERS.items():
            names = list(obj.GetSamplerList(sampler_type))
            if names:
                info["samplers"][key] = names
        for sampler in info["samplers"].get("mesh", []):
            target = obj.GetMeshSamplerTarget(sampler)
            info.setdefault("mesh_sampler_targets", {})[sampler] = target.GetName() if target is not None else None
    return info


def set_particle(args):
    """Turn emission on/off at a frame; PopcornFX also loop, loop_interval, mesh sampler targets."""
    obj = _particle(args["name"])
    done = []
    if "emit" in args:
        require_success(obj.SetEmit(time_arg(args), bool(args["emit"])), "iClone could not change emission")
        done.append("emit")
    popcorn = hasattr(obj, "SetLoop")
    if any(k in args for k in ("loop", "loop_interval", "mesh_sampler", "mesh_sampler_target", "clear_mesh_sampler")) and not popcorn:
        raise ValueError("%s is not a PopcornFX object" % obj.GetName())
    if "loop" in args:
        require_success(obj.SetLoop(bool(args["loop"])), "iClone could not change looping")
        done.append("loop")
    if "loop_interval" in args:
        require_success(obj.SetLoopInterval(float(args["loop_interval"])), "iClone could not change the loop interval")
        done.append("loop_interval")
    if "mesh_sampler" in args:
        sampler = args["mesh_sampler"]
        if args.get("clear_mesh_sampler"):
            require_success(obj.ClearMeshSamplerTarget(sampler), "iClone could not clear the mesh sampler target")
            done.append("clear_mesh_sampler")
        elif args.get("mesh_sampler_target"):
            require_success(obj.SetMeshSamplerTarget(sampler, find_by_name(args["mesh_sampler_target"])), "iClone could not set the mesh sampler target")
            done.append("mesh_sampler_target")
    return {"status": "ok", "name": obj.GetName(), "applied": done}


def add_popcornfx_attribute_key(args):
    """Key a PopcornFX attribute (by name) with a float vector at a frame."""
    obj = _particle(args["name"])
    if not hasattr(obj, "AddAttributeKey"):
        raise ValueError("%s is not a PopcornFX object" % obj.GetName())
    value = RLPy.FloatVector()
    for item in args["value"]:
        value.push_back(float(item))
    require_success(obj.AddAttributeKey(args["attribute"], time_arg(args), value), "iClone could not add the attribute key")
    return {"status": "ok", "name": obj.GetName(), "attribute": args["attribute"]}


def remove_popcornfx_emit_keys(args):
    require_confirm(args, "DELETE_EMIT_KEYS")
    obj = _particle(args["name"])
    if not hasattr(obj, "RemoveEmitKeys"):
        raise ValueError("%s is not a PopcornFX object" % obj.GetName())
    require_success(obj.RemoveEmitKeys(), "iClone could not remove the emit keys")
    return {"status": "ok", "name": obj.GetName()}


def register(registry):
    def add(name, handler, description, properties, required=()):
        registry[name] = {"handler": handler, "main_thread": True, "description": description,
                          "inputSchema": {"type": "object", "properties": properties, "required": list(required)}}

    name = {"type": "string", "description": "Particle or PopcornFX object name."}
    frame = {"type": "integer", "minimum": 0, "description": "Frame index; default is the current time."}
    add("get_particle_info", get_particle_info, "Read a particle object (emitting) or PopcornFX object (loop, attributes, samplers, emit keys).", {"name": name}, ["name"])
    add("set_particle", set_particle,
        "Set emission at a frame (emit); PopcornFX also loop, loop_interval, and a mesh sampler target (mesh_sampler + mesh_sampler_target, or clear_mesh_sampler).",
        {"name": name, "frame": frame, "emit": {"type": "boolean"}, "loop": {"type": "boolean"}, "loop_interval": {"type": "number"},
         "mesh_sampler": {"type": "string"}, "mesh_sampler_target": {"type": "string"}, "clear_mesh_sampler": {"type": "boolean"}}, ["name"])
    add("add_popcornfx_attribute_key", add_popcornfx_attribute_key, "Key a PopcornFX attribute with a float vector at a frame.",
        {"name": name, "attribute": {"type": "string"}, "value": {"type": "array", "items": {"type": "number"}}, "frame": frame},
        ["name", "attribute", "value"])
    add("remove_popcornfx_emit_keys", remove_popcornfx_emit_keys, "Delete all emit keys of a PopcornFX object. Destructive.",
        {"name": name, "confirm": {"type": "string", "enum": ["DELETE_EMIT_KEYS"]}}, ["name", "confirm"])
