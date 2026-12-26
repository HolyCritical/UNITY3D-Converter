"""Entry point for the packaged UNITY3D-Converter.exe.

PyInstaller runs this as the top-level script, so it imports the (obfuscated)
u3dconv package by its full name rather than relatively. When the exe is double-
clicked with no command it opens the app; a failure keeps the window up so the
error can be read.
"""

import sys
import traceback

from u3dconv.cli import COMMANDS, main


def run() -> int:
    if not getattr(sys, "frozen", False) or (sys.argv[1:2] and sys.argv[1] in COMMANDS):
        return main()
    try:
        code = main()
    except Exception:
        traceback.print_exc()
        code = 1
    if code:
        input("\n  Press Enter to close this window.")
    return code


if __name__ == "__main__":
    sys.exit(run())
