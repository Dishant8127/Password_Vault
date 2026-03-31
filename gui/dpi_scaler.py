import ctypes

def _get_scale_factor():
    try:
        user32 = ctypes.windll.user32
        dpi = user32.GetDpiForSystem()
        return dpi / 96.0
    except Exception:
        pass
        
    try:
        hdc = ctypes.windll.user32.GetDC(0)
        dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)
        ctypes.windll.user32.ReleaseDC(0, hdc)
        return dpi / 96.0
    except Exception:
        pass
        
    return 1.0

SCALE_FACTOR = _get_scale_factor()

def scale(value):
    """
    Scales a UI pixel dimension dynamically according to the system's display scaling.
    If system is at 125%, scale(100) -> 125.
    """
    return int(value * SCALE_FACTOR)

def scale_tuple(*args):
    """
    Scales multiple values at once (e.g. for (width, height))
    usage: w, h = scale_tuple(32, 32)
    """
    return tuple(int(val * SCALE_FACTOR) for val in args)
