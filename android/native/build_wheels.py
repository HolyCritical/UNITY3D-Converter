"""Cross-compile the converter's native Python packages for Android.

None of them has an Android build on PyPI. The pinned sources are downloaded,
checked against their SHA-256, compiled with the Android NDK and packed as
wheels, which Chaquopy then installs into the APK.

    python build_wheels.py --ndk <android-ndk-r27d> [--source <u3dconv sources>]

Needs Python 3.11 with Cython, the Python version inside the APK.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
PYTHON = "3.11.17-0"  # must be the one the Chaquopy version in use ships
TARGET = "https://repo.maven.apache.org/maven2/com/chaquo/python/target"
API = 24

# ABI -> compiler prefix
ABIS = {
    "arm64-v8a": "aarch64-linux-android",
    "armeabi-v7a": "armv7a-linux-androideabi",
    "x86": "i686-linux-android",
    "x86_64": "x86_64-linux-android",
}

SDISTS = {
    "unitypy-1.25.4": "UnityPy",
    "texture2ddecoder-1.0.6": "texture2ddecoder",
    "astc_encoder_py-0.1.12": "astc-encoder-py",
    "lz4-4.4.5": "lz4",
    "brotli-1.2.0": "brotli",
    "pillow-11.3.0": "pillow",
    "markupsafe-3.0.4": "markupsafe",
    "tpk_ar-0.2.4": "tpk_ar",
}

# Fixes for the pinned sources: file -> (old text, new text), each found once.
PATCHES = {
    "unitypy-1.25.4/UnityPyBoost/TypeTreeHelper.cpp": [
        # Python's "C" format stores an int. With a char, the other three bytes
        # land on the next variable, which on 32-bit x86 is the node pointer.
        ("    char endian;\n", "    int endian;\n"),
        # The data has no alignment, and 32-bit ARM may crash on such reads.
        ("    T value = *(T *)reader->ptr;\n",
         "    T value;\n    memcpy(&value, reader->ptr, sizeof(T));\n"),
        ("        T value = *ptr++;\n",
         "        T value;\n        memcpy(&value, ptr++, sizeof(T));\n"),
        ("    *length = *(int32_t *)reader->ptr;\n",
         "    memcpy(length, reader->ptr, sizeof(int32_t));\n"),
        ("#include <cstdint>\n", "#include <cstdint>\n#include <cstring>\n"),
    ],
}


def fetch(url: str, path: Path, sha256: str = "") -> Path:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(url) as src, open(str(path) + ".tmp", "wb") as dst:
            shutil.copyfileobj(src, dst)
        os.replace(str(path) + ".tmp", path)
    if sha256 and hashlib.sha256(path.read_bytes()).hexdigest() != sha256:
        path.unlink()
        raise SystemExit(f"{path.name}: wrong SHA-256, deleted")
    return path


def unpack_sources(work: Path) -> dict:
    hashes = dict(
        reversed(line.split()) for line in (HERE / "sources.sha256").read_text().splitlines() if line)
    out = {}
    for stem, project in SDISTS.items():
        name = stem + ".tar.gz"
        url = f"https://files.pythonhosted.org/packages/source/{project[0].lower()}/{project}/{name}"
        archive = fetch(url, work / "dl" / name, hashes[name])
        if not (work / "src" / stem).exists():
            with tarfile.open(archive) as tar:
                tar.extractall(work / "src", filter="data")
            patch(work / "src", stem)
        out[stem.rsplit("-", 1)[0]] = work / "src" / stem
    return out


def patch(src: Path, stem: str) -> None:
    for name, changes in PATCHES.items():
        if name.split("/")[0] != stem:
            continue
        text = (src / name).read_bytes().decode().replace("\r\n", "\n")
        for old, new in changes:
            if text.count(old) != 1:
                raise SystemExit(f"{name}: expected once: {old.strip()}")
            text = text.replace(old, new)
        (src / name).write_bytes(text.encode())


def unpack_python(work: Path, abi: str) -> Path:
    root = work / "python" / abi
    if not root.exists():
        name = f"target-{PYTHON}-{abi}.zip"
        with zipfile.ZipFile(fetch(f"{TARGET}/{PYTHON}/{name}", work / "dl" / name)) as zf:
            zf.extractall(root)
    return root


class Ext:
    """One extension module: where it goes and what it is made of."""

    def __init__(self, module, sources, include=(), flags=(), std=""):
        self.module, self.sources = module, [Path(s) for s in sources]
        self.include, self.flags, self.std = include, list(flags), std


def third_party(src: dict, abi: str) -> dict:
    """Wheel name -> (version, package folder, package name, extensions)."""
    boost = src["unitypy"] / "UnityPyBoost"
    t2d = src["texture2ddecoder"] / "src"
    astc = src["astc_encoder_py"] / "src"
    lz4 = src["lz4"]
    libs = lz4 / "lz4libs"
    brotli = src["brotli"]
    pil = src["pillow"] / "src"
    setup = (src["pillow"] / "setup.py").read_text(encoding="utf-8")
    imaging = [
        re.findall(r'"(\w+)"', re.search(rf"^{name} = \((.*?)\)", setup, re.S | re.M).group(1))
        for name in ("_IMAGING", "_LIB_IMAGING")]

    # astc_encoder picks a module by processor, see shims/archspec. 32-bit x86
    # has no name of its own there, so its "none" module holds the SSE2 build,
    # which every Android device of that kind can run.
    kind, simd = {
        "arm64-v8a": ("neon", {"NEON": 1}),
        "armeabi-v7a": ("none", {}),
        "x86": ("none", {"SSE": 20}),
        "x86_64": ("sse41", {"SSE": 41, "POPCNT": 1}),
    }[abi]
    astc_flags = [f"-DASTCENC_{k}={simd.get(k, 0)}" for k in ("NEON", "SVE", "SSE", "AVX", "POPCNT", "F16C")]
    if abi == "x86_64":
        astc_flags += ["-msse4.1", "-mpopcnt"]
    limited = ["-DPy_LIMITED_API=0x03070000", '-DMODULE_NAME="module_name"']

    return {
        "UnityPy": ("1.25.4", src["unitypy"] / "UnityPy", [
            Ext("UnityPy/UnityPyBoost", boost.glob("*.cpp"), [boost], std="c++20")]),
        "texture2ddecoder": ("1.0.6", src["texture2ddecoder"] / "texture2ddecoder", [
            Ext("texture2ddecoder/_texture2ddecoder",
                [p for p in t2d.rglob("*.cpp") if p.name not in ("Texture2DDecoder.cpp", "AssemblyInfo.cpp")],
                [t2d / "Texture2DDecoder"], ["-fms-extensions"], "c++17")]),
        "astc_encoder_py": ("0.1.12", src["astc_encoder_py"] / "astc_encoder", [
            Ext(f"astc_encoder/_encoder_{kind}",
                [astc / "pybind.cpp", astc / "astcenc_error_metrics.cpp",
                 *(p for p in (astc / "astc-encoder" / "Source").glob("astcenc_*.cpp")
                   if "astcenccli" not in p.name and "platform_isa" not in p.name)],
                [astc / "astc-encoder" / "Source"],
                # No fused multiply-add, so ARM gives the same bytes as a PC.
                [*limited, f"-DINIT_FUNC_NAME=PyInit__encoder_{kind}", "-ffp-contract=off", *astc_flags],
                "c++14")]),
        "lz4": ("4.4.5", lz4 / "lz4", [
            Ext("lz4/_version", [lz4 / "lz4" / "_version.c", libs / "lz4.c"], [libs]),
            Ext("lz4/block/_block", [lz4 / "lz4/block/_block.c", libs / "lz4.c", libs / "lz4hc.c"], [libs]),
            Ext("lz4/frame/_frame", [
                lz4 / "lz4/frame/_frame.c", *(libs / n for n in ("lz4.c", "lz4hc.c", "lz4frame.c", "xxhash.c"))],
                [libs])]),
        "Brotli": ("1.2.0", brotli / "python" / "brotli.py", [
            Ext("_brotli", [brotli / "python" / "_brotli.c", *(
                p for d in ("common", "dec", "enc") for p in (brotli / "c" / d).glob("*.c"))],
                [brotli / "c" / "include"])]),
        # Without the codecs for image files: the converter only handles raw pixels.
        "pillow": ("11.3.0", pil / "PIL", [
            Ext("PIL/_imaging", [
                pil / "_imaging.c", *(pil / f"{n}.c" for n in imaging[0]),
                *(pil / "libImaging" / f"{n}.c" for n in imaging[1])],
                [pil / "libImaging"], ['-DPILLOW_VERSION="11.3.0"'])]),
        "MarkupSafe": ("3.0.4", src["markupsafe"] / "src" / "markupsafe", [
            Ext("markupsafe/_speedups", [src["markupsafe"] / "src/markupsafe/_speedups.c"])]),
    }


def converter(source: Path, work: Path) -> tuple:
    """Turn the converter's own modules into C."""
    from Cython.Build import cythonize
    from Cython.Compiler import Options

    Options.docstrings = False
    Options.emit_code_comments = False
    build = work / "u3dconv"
    shutil.rmtree(build, ignore_errors=True)
    # The command line is not part of the app.
    names = [p for p in sorted(source.glob("*.py")) if p.stem not in ("__init__", "__main__", "cli", "console")]
    (build / "u3dconv").mkdir(parents=True)
    for p in [*names, source / "__init__.py"]:
        shutil.copy(p, build / "u3dconv")
    version = re.search(r'__version__ = "(.+?)"', (source / "__init__.py").read_text()).group(1)
    here = os.getcwd()
    os.chdir(build)
    try:
        cythonize(
            [f"u3dconv/{p.name}" for p in names], language_level=3, quiet=True,
            compiler_directives={"annotation_typing": False, "embedsignature": False})
    finally:
        os.chdir(here)
    return version, [Ext(f"u3dconv/{p.stem}", [build / "u3dconv" / f"{p.stem}.c"]) for p in names]


class Compiler:
    def __init__(self, ndk: Path, work: Path, pool: ThreadPoolExecutor):
        host = "windows-x86_64" if os.name == "nt" else "linux-x86_64"
        self.clang = ndk / "toolchains/llvm/prebuilt" / host / "bin" / ("clang.exe" if os.name == "nt" else "clang")
        self.work, self.pool = work, pool

    def run(self, args: list) -> None:
        done = subprocess.run([str(a) for a in args], capture_output=True, text=True, errors="replace")
        if done.returncode:
            raise SystemExit(f"failed: {args[-1]}\n{done.stderr[-4000:]}")

    def objects(self, abi: str, ext: Ext, python: Path) -> tuple:
        """Start compiling and return (extension, object files, pending jobs)."""
        out = self.work / "obj" / abi / ext.module.replace("/", ".")
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir(parents=True)
        base = [self.clang, f"--target={ABIS[abi]}{API}", "-O3", "-DNDEBUG", "-fPIC", "-fvisibility=hidden",
                "-fno-strict-aliasing", "-w", *ext.flags,
                f"-ffile-prefix-map={self.work}=.",  # keeps this computer's paths out of the APK
                *(f"-I{i}" for i in ext.include), f"-I{python / 'include/python3.11'}"]
        objects, jobs = [], []
        for n, source in enumerate(ext.sources):
            obj = out / f"{n}-{source.stem}.o"
            std = [f"-std={ext.std}"] if ext.std and source.suffix == ".cpp" else []
            objects.append(obj)
            jobs.append(self.pool.submit(self.run, [*base, *std, "-c", "-o", obj, source]))
        return ext, objects, jobs

    def link(self, abi: str, objects: list, python: Path, out: Path) -> bytes:
        self.run([
            str(self.clang).replace("clang.exe", "clang++.exe") if os.name == "nt" else f"{self.clang}++",
            f"--target={ABIS[abi]}{API}", "-shared", "-s", "-static-libstdc++", "-Wl,--no-undefined",
            "-Wl,-z,max-page-size=16384", "-Wl,--build-id=none", *objects,
            f"-L{python / 'jniLibs' / abi}", "-lpython3.11", "-lm", "-llog", "-o", out])
        return out.read_bytes()


def write_wheel(folder: Path, name: str, version: str, tag: str, files: dict) -> None:
    info = f"{name}-{version}.dist-info"
    files = {
        **files,
        f"{info}/METADATA": f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n".encode(),
        f"{info}/WHEEL": f"Wheel-Version: 1.0\nGenerator: build_wheels\nRoot-Is-Purelib: false\nTag: {tag}\n".encode(),
    }
    record = io.StringIO()
    for path, data in files.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
        record.write(f"{path},sha256={digest},{len(data)}\n")
    record.write(f"{info}/RECORD,,\n")
    files[f"{info}/RECORD"] = record.getvalue().encode()
    folder.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(folder / f"{name}-{version}-{tag}.whl", "w", zipfile.ZIP_DEFLATED) as zf:
        for path, data in files.items():
            zf.writestr(zipfile.ZipInfo(path, (2026, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)


def package_files(root: Path) -> dict:
    """The Python side of a package, without its C sources and stubs."""
    if root.is_file():
        return {root.name: root.read_bytes()}
    return {
        f"{root.name}/{p.relative_to(root).as_posix()}": p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file() and p.suffix in (".py", ".tpk") and "__pycache__" not in p.parts}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ndk", type=Path, required=True)
    parser.add_argument("--work", type=Path, default=HERE / "work")
    parser.add_argument("--out", type=Path, default=HERE.parent / "wheels")
    parser.add_argument("--source", type=Path, help="readable u3dconv sources; without them its own wheels are left as they are")
    parser.add_argument("--abi", choices=ABIS, action="append")
    parser.add_argument("--only", metavar="PACKAGE", help="build just this one, such as UnityPy or u3dconv")
    args = parser.parse_args()
    if sys.version_info[:2] != (3, 11):
        parser.error("needs Python 3.11")

    args.work = args.work.resolve()
    sources = unpack_sources(args.work)
    own = converter(args.source.resolve(), args.work) if args.source else None
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        cc = Compiler(args.ndk.resolve(), args.work, pool)
        plan = []
        for abi in args.abi or ABIS:
            python = unpack_python(args.work, abi)
            for name, (version, root, exts) in third_party(sources, abi).items():
                if args.only not in (None, name):
                    continue
                plan.append((abi, python, name, version, package_files(root), [cc.objects(abi, e, python) for e in exts]))
            if own and args.only in (None, "u3dconv"):
                init = {"u3dconv/__init__.py": (args.source / "__init__.py").read_bytes(),
                        "u3dconv/webui.html": (HERE.parents[1] / "u3dconv" / "webui.html").read_bytes()}
                plan.append((abi, python, "u3dconv", own[0], init, [cc.objects(abi, e, python) for e in own[1]]))
        for abi, python, name, version, files, exts in plan:
            for ext, objects, jobs in exts:
                for job in jobs:
                    job.result()
                files[ext.module + ".so"] = cc.link(abi, objects, python, objects[0].parent / "out.so")
            write_wheel(args.out, name, version, f"cp311-cp311-android_{API}_{abi.replace('-', '_')}", files)
            print(f"{abi:12} {name}", flush=True)

    # Plain Python. The "+android" keeps pip from preferring the real packages.
    for name, version, root in (
            ("archspec", "0.2.9+android", HERE / "shims" / "archspec"),
            ("fmod_toolkit", "0.1.3+android", HERE / "shims" / "fmod_toolkit"),
            ("tpk_ar", "0.2.4", sources["tpk_ar"] / "tpk_ar")):  # on PyPI as source only
        write_wheel(args.out, name, version, "py3-none-any", package_files(root))
    return 0


if __name__ == "__main__":
    sys.exit(main())
