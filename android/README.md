# Android app

The converter as an Android app. It runs the same code and the same page as the
Windows version, inside the app, and needs no network.

Works on Android 7 and newer, on ARM and x86, 32-bit and 64-bit.

## Build

Needs JDK 17 or newer, the Android SDK, the Android NDK r27d, and Python 3.11
with Cython (`pip install cython`).

1. Build the native packages. None of them has an Android build on PyPI.

   ```
   python native/build_wheels.py --ndk path/to/android-ndk-r27d
   ```

   The converter's own wheels are already in `wheels/`, compiled.

2. Build the APK.

   ```
   gradlew assembleRelease
   ```

   It lands in `app/build/outputs/apk/release/`. If Python 3.11 is not on the
   path, add `-Pu3d.python=path/to/python`.

The APK is unsigned unless there is a `signing.properties` here, or its path is
given with `-Pu3d.signing=`:

```
storeFile=release.p12
storePassword=...
keyAlias=...
keyPassword=...
```

Neither the key nor this file belongs in the repository. An update only installs
over an app signed with the same key.

## Layout

| | |
|---|---|
| `app/src/main/java` | The window, the file pickers and the notification |
| `app/src/main/python/shell.py` | Starts the converter's page and passes packs in and out |
| `native/build_wheels.py` | Compiles the native packages for all four processor types |
| `native/shims` | Stand-ins for two packages that do not work, or are not needed, on Android |
| `wheels` | What goes into the APK |

Python stays at 3.11, the last version Chaquopy offers for 32-bit devices.
BlueStacks' default instance is one of those.
