# .UNITY3D Android 2 iOS

Converts Unity asset packs from Android to iOS, and checks that iOS can read
the result.

## Use it

1. Download `UNITY3D-Converter.exe` from [Releases](../../releases/latest).
   It is a single file. No installer and no Python needed.
2. Double-click it. The converter opens in your browser.
3. Drop your pack on the page: a folder, a `.zip` or a single `.unity3d` file.
4. Pick a texture quality, press **Convert to iOS**, then download the result.

You can also drop a pack straight onto the `.exe`. Everything runs on your
computer and nothing is uploaded. Close the black window to quit.

Windows may warn about an unknown publisher, because the file is not signed.

## What it does

| | |
|---|---|
| Platform | Marks every bundle as built for iOS |
| Textures | Re-encodes ETC, ETC2, ATC, DXT and BC textures to ASTC, with every mipmap and cubemap face |
| Shaders | Links each material, preload list and UI component to the iOS copy of the package it used on Android |
| Paths | Renames `android` folders to `ios`, on disk and inside the bundles |
| Sound banks | Checks them and copies them unchanged |

Anything else in the pack is copied as it is.

### The iOS check

After converting, every bundle is opened again from disk. The check fails if:

- it is not marked as iOS, or still links to an Android package or path
- a texture is in a format iOS cannot read, or its data is not exactly the size
  the GPU will read
- it contains a shader compiled for Android only
- any other object differs from the original in any way

The check covers the files, not the game. Try the pack on a device before you
share it. ASTC needs an A8 chip (iPhone 6) or newer.

## Command line

```
UNITY3D-Converter.exe convert "D:\My pack"
UNITY3D-Converter.exe check   "D:\My pack - iOS"
UNITY3D-Converter.exe inspect "D:\My pack"
```

`convert` writes `D:\My pack - iOS` next to the original. A `.zip` gives a `.zip`.

| option | default | meaning |
|---|---|---|
| `-o` | next to the source | where to write; a name ending in `.zip` makes a zip |
| `--astc-block` | `6` | `4` sharpest, `6` balanced, `8` small, `12` smallest |
| `--dry-run` | off | try everything, write nothing |
| `--report` | none | write a JSON report |
| `--keep-platform-dirs` | off | do not rename `android` folders |
| `--flatten` | off | drop wrapper folders from the output |
| `--aggressive` | off | also compress uncompressed textures |
| `--no-mips` | off | drop mipmaps |
| `--packer` | `original` | `original`, `none`, `lz4`, `lz4hc`, `lzma` |
| `--jobs` | all cores but one | threads to use |
| `--no-verify` | off | skip the iOS check |

Commands written for version 1.0 still work, except `--to android`, which never
did anything. Folders are now renamed to `ios` by default.

## Run from source

Needs Python 3.11 or newer. `start-webclient.bat` sets everything up on the
first run and opens the app. `build-exe.bat` builds `dist\UNITY3D-Converter.exe`.

```
.venv\Scripts\python.exe -m u3dconv convert "D:\My pack"
.venv\Scripts\python.exe -m unittest discover tests
```

## Notes

- Works on extracted packs, not on APK or IPA files. Native code is not converted.
- The iOS shader packages are found by name: Unity calls a bundle's archive
  `CAB-` plus the MD4 of its path, so the iOS name follows from the iOS path. If a
  game uses other names, set `U3DCONV_IOS_SHADER_CAB=shadervariants.unity3d=<hash>`.

## License

MIT, see [LICENSE](LICENSE).
