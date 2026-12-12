import RLPy


_SEARCH_TYPES = (
    RLPy.EObjectType_Prop,
    RLPy.EObjectType_Avatar,
    RLPy.EObjectType_Camera,
    RLPy.EObjectType_Particle,
    RLPy.EObjectType_Light,
    RLPy.EObjectType_SpotLight,
    RLPy.EObjectType_PointLight,
    RLPy.EObjectType_DirectionalLight,
)

for _extra in ("Path", "Hair", "Cloth", "Accessory", "PopcornFX", "MDProp", "Sky"):
    if hasattr(RLPy, "EObjectType_" + _extra):
        _SEARCH_TYPES += (getattr(RLPy, "EObjectType_" + _extra),)


def find_by_name(name):
    # The active Preview Camera is not always returned by FindObject, even
    # though it is a valid camera with a transform control.
    current_camera = RLPy.RScene.GetCurrentCamera()
    if current_camera is not None and current_camera.GetName() == name:
        return current_camera
    for object_type in _SEARCH_TYPES:
        obj = RLPy.RScene.FindObject(object_type, name)
        if obj is not None:
            return obj
    # FindObject misses the Preview Camera once another camera is current; FindObjects still lists it (2026-12-12).
    for obj in RLPy.RScene.FindObjects(RLPy.EObjectType_Camera):
        if obj.GetName() == name:
            return obj
    raise ValueError("Object not found: %s" % name)
