"""Stands in for fmod_toolkit, which has no Android build.

UnityPy imports it at start-up but only calls it to export audio clips, which
the converter never does.
"""


def raw_to_wav(*args, **kwargs):
    raise NotImplementedError("audio export is not available on Android")
