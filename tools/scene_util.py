"""Small conversion helpers shared by the scene, props, mesh, path, particle and physics tools."""
import math

import RLPy

from tools.common import frame_time, current_frame


def vec(v):
    return {"x": v.x, "y": v.y, "z": v.z}


def to_vec3(value, default=(0.0, 0.0, 0.0)):
    value = value or {}
    return RLPy.RVector3(value.get("x", default[0]), value.get("y", default[1]), value.get("z", default[2]))


def _euler_matrix(rx, ry, rz, transpose, zyx):
    """Row-major 3x3 rotation from Euler radians (nine floats; RMatrix3.FromEulerAngle's return fits no constructor)."""
    cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    x = [[1, 0, 0], [0, cx, -sx], [0, sx, cx]]
    y = [[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]
    z = [[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]
    a, b, c = (z, y, x) if zyx else (x, y, z)
    m = [[sum(a[i][k] * sum(b[k][j2] * c[j2][j] for j2 in range(3)) for k in range(3)) for j in range(3)] for i in range(3)]
    if transpose:
        m = [list(r) for r in zip(*m)]
    return m


def euler_to_quat(degrees):
    """RQuaternion for Euler degrees (XYZ order). iClone's matrix convention is not documented, so try the four
    product/transpose layouts and keep the one whose ToEulerAngle(XYZ) gives the input angles back."""
    degrees = degrees or {}
    angles = [math.radians(degrees.get(k, 0)) for k in "xyz"]
    for zyx in (False, True):
        for transpose in (False, True):
            m = _euler_matrix(*angles, transpose=transpose, zyx=zyx)
            matrix = RLPy.RMatrix3(*[m[i][j] for i in range(3) for j in range(3)])
            back = matrix.ToEulerAngle(RLPy.EEulerOrder_XYZ)
            if all(abs(math.atan2(math.sin(a - b), math.cos(a - b))) < 1e-3 for a, b in zip(angles, (back.x, back.y, back.z))):
                quaternion = RLPy.RQuaternion()
                quaternion.FromRotationMatrix(matrix)
                return quaternion
    raise RuntimeError("Could not build a rotation for %s (no matrix layout round-trips through ToEulerAngle)" % degrees)


def quat_to_euler(quaternion):
    angles = quaternion.ToRotationMatrix().ToEulerAngle(RLPy.EEulerOrder_XYZ)
    return {"x": math.degrees(angles.x), "y": math.degrees(angles.y), "z": math.degrees(angles.z)}


def transform_dict(transform):
    return {
        "position": vec(transform.T()),
        "rotation_degrees": quat_to_euler(transform.R()),
        "scale": vec(transform.S()),
    }


def time_arg(args, key="frame"):
    """RTime for an optional frame argument (current time when absent)."""
    return frame_time(args[key]) if key in args and args[key] is not None else RLPy.RGlobal.GetTime()


def frame_arg(args, key="frame"):
    return int(args[key]) if key in args and args[key] is not None else current_frame()


def ok(result, message):
    """Raise unless an RStatus (or the first item of a [status, ...] list) is success."""
    status = result[0] if isinstance(result, (list, tuple)) else result
    if status != RLPy.RStatus.Success:
        raise RuntimeError(message)


def pair(result):
    """(status, value) of a std::pair result: the real build returns a tuple, the RLPy.py wrapper class has first/second."""
    if hasattr(result, "first"):
        return result.first, result.second
    return result[0], result[1]


def out_values(result, message):
    """Values of an out-parameter call that SWIG returns as [status, value, ...]."""
    if not isinstance(result, (list, tuple)):
        raise RuntimeError("%s: iClone returned only a status, no value" % message)
    ok(result, message)
    return list(result[1:])


def require_confirm(args, expected):
    if args.get("confirm") != expected:
        raise ValueError("confirm must be %s" % expected)


def check_file(path, what="File"):
    import os
    if not path or not os.path.isfile(path):
        raise ValueError("%s not found: %s" % (what, path))
    return path


def check_parent_dir(path):
    import os
    if not path or not os.path.isdir(os.path.dirname(os.path.abspath(path))):
        raise ValueError("Output folder does not exist: %s" % path)
    return path
