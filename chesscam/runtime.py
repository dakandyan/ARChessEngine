import importlib

_tracking = None
_error = None


def preload_hand_tracking():
    global _tracking, _error
    if _tracking is None and _error is None:
        try:
            _tracking = importlib.import_module('mediapipe')
        except Exception as exc:
            _error = f'{type(exc).__name__}: {exc}'


def hand_runtime():
    preload_hand_tracking()
    if _error:
        raise RuntimeError(_error)
    return _tracking
