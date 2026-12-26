"""Stands in for archspec, which does not recognise Android processors.

astc_encoder asks it which build of its encoder to load. Each part of the APK
holds exactly one build, made for what every device of that kind supports.
"""

import platform
from types import SimpleNamespace


def host():
    machine = platform.machine()
    if machine == "x86_64" and platform.architecture()[0] == "32bit":
        machine = "i686"  # a 32-bit app on a 64-bit kernel
    if machine in ("aarch64", "armv8l") and platform.architecture()[0] == "32bit":
        machine = "arm"
    return SimpleNamespace(
        name=machine, family=SimpleNamespace(name=machine),
        features={"sse2", "sse4_1"} if machine == "x86_64" else set())
