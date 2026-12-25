import RLPy


def current_time():
    return RLPy.RGlobal.GetTime()


def frame_time(frame=None):
    if frame is None:
        return current_time()
    return RLPy.RGlobal.GetFps().IndexedFrameTime(int(frame))


def leave_frame(frame):
    """Before sampling poses from `frame`: a jump to the current frame does not re-evaluate a project just loaded (its bones read 92 cm off)."""
    RLPy.RGlobal.SetTime(frame_time(frame + 1))


def ms_time(ms):
    """RTime from milliseconds (RTime() takes no argument and its unit is a tick, not a ms)."""
    return RLPy.RTick.FromMilliSecond(float(ms))


def time_ms(time):
    return int(round(RLPy.RTick.ToMilliSecond(time.ToInt())))


def current_frame():
    return RLPy.RGlobal.GetFps().GetFrameIndex(current_time())


def require_unit_interval(value, field):
    value = float(value)
    if value < 0.0 or value > 1.0:
        raise ValueError("%s must be between 0 and 1" % field)
    return value


def require_success(result, message):
    if result != RLPy.RStatus.Success:
        raise RuntimeError(message)
    return result


def rl_string(value):
    if value is None:
        return None
    to_string = getattr(value, "ToString", None)
    if callable(to_string):
        try:
            return to_string()
        except Exception:
            pass
    return str(value)


def items(vector):
    """Copies of the elements of a SWIG std::vector. Iterating yields bare SwigPyObjects (smoke r3), and vector[i]
    is a reference into the vector: kept past the vector's life it dangled and crashed iClone (smoke r4). Copying
    works for RVisemeKey but crashed iClone for RReachKey (holds an object pointer): read those in place."""
    return [type(vector[i])(vector[i]) for i in range(len(vector))]
