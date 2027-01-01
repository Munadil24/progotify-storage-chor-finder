"""Builds Progotify Storage Chor Finder.

    python build.py            dist/Progotify-Storage-Chor-Finder.exe  and  dist/storage_chor_finder.bat
    python build.py --bat      only the .bat (needs no compiler; runs with a Python that is already installed)
    python3 build.py --mac     dist/Progotify-Storage-Chor-Finder-Mac.dmg (on a Mac with the Xcode command line tools)

The .exe needs a MinGW-w64 compiler (gcc + windres). It works on Windows and on Linux.
"""
import base64, hashlib, io, lzma, os, pathlib, plistlib, re, shutil, struct, subprocess, sys, time, urllib.request, zipfile

ROOT = pathlib.Path(__file__).resolve().parent
SRC, ASSETS, WORK, DIST = ROOT / "src", ROOT / "assets", ROOT / "build", ROOT / "dist"
NAME = "Progotify-Storage-Chor-Finder"
MARK = b"#PROGOTIFY-" + b"SCRIPT#"          # the launcher looks for this around the script

PY_URL = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip"
PY_SHA256 = "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3"
PY_FILES = ["python.exe", "python312.dll", "python312._pth", "vcruntime140.dll", "_ctypes.pyd", "_socket.pyd", "select.pyd",
            "libffi-8.dll", "LICENSE.txt"]
WV_URL = "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.4443.33/microsoft.web.webview2.1.0.4443.33.nupkg"
WV_SHA256 = "a570cb0767db31c525040c4f889aa32cedbd71ff92d5fc2e0e98b85f9530d44b"
MAX_SIZE = 5_000_000                        # the .exe and the .dmg must stay below 5 MB
MAC_MIN = "13.0"
# the only standard-library modules the tool uses
PY_MODULES = set("""_weakrefset collections collections.abc contextlib copyreg ctypes ctypes._endian ctypes.util ctypes.wintypes enum fnmatch
 functools importlib importlib._abc importlib._bootstrap importlib._bootstrap_external json json.decoder json.encoder json.scanner keyword
 linecache locale operator re re._casefix re._compiler re._constants re._parser reprlib signal struct subprocess textwrap threading token
 tokenize traceback types warnings socket selectors abc ast bisect codecs codeop copy datetime genericpath heapq io ntpath os posixpath
 runpy site _sitebuiltins stat weakref zipimport _collections_abc __future__ random string""".split())
SKIP_CODECS = re.compile(r"encodings\.(gb|big5|euc|shift|iso2022|hz|johab|idna|punycode|mac|koi|bz2|zlib|uu|quopri|rot|hex|base64|ptcp|kz|tis|hp_)")

read = lambda p: p.read_text(encoding="utf-8")
b64 = lambda p: base64.b64encode((ASSETS / p).read_bytes()).decode()


def fonts():
    bangla = "U+964-965,U+980-9FF,U+200C-200D,U+25CC"
    latin = "U+0-963,U+2000-200B,U+200E-20CF,U+2100-22FF"
    faces = [("UN Bangla R", "400 500", "un-Regular", bangla, "113%"), ("UN Bangla R", "600 700", "un-Bold", bangla, "113%")]
    faces += [("Hind Siliguri R", w, f"hind-siliguri-{w}", latin, "100%") for w in ("400", "600", "700")]
    return "".join(f"@font-face{{font-family:'{n}';font-weight:{w};src:url(data:font/woff2;base64,{b64(f'fonts/{f}.woff2')}) "
                   f"format('woff2');unicode-range:{u};size-adjust:{s}}}\n" for n, w, f, u, s in faces)


def pages(name):
    return read(SRC / name).replace("/*FONTS*/", fonts()).replace("@@FAV@@", b64("favicon.png")).replace("@@SIG@@", b64("progotify-logo.png"))


def script():
    """The whole tool as one Python script: scanner + worker + report page."""
    worker, page, widget = read(SRC / "worker.py"), pages("report.html"), read(SRC / "widget.html")     # the widget takes its fonts from the report
    loading = read(SRC / "mac/loading.html")
    assert "'''" not in worker + page + widget + loading
    s = read(SRC / "scanner.py").replace("@@WORKER@@", worker).replace("@@HTML@@", page).replace("@@WIDGET@@", widget).replace("@@LOADING@@", loading)
    compile(s, "storage_chor_finder", "exec")
    assert MARK not in s.encode()
    return s


def fetch(name, url, sha256):
    f = WORK / name
    if not f.exists():
        print("downloading", url)
        with urllib.request.urlopen(url) as r: f.write_bytes(r.read())
    if hashlib.sha256(f.read_bytes()).hexdigest() != sha256:
        f.unlink(); sys.exit(f"{name} does not match its expected SHA-256")
    return zipfile.ZipFile(f)


def runtime(webview):
    """A small part of the official Python for Windows, and the WebView2 loader, packed for the .exe."""
    src = fetch("python-embed.zip", PY_URL, PY_SHA256)
    lib = zipfile.ZipFile(io.BytesIO(src.read("python312.zip"))); out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as o:
        for i in sorted(lib.namelist()):
            m = re.sub(r"(/__init__)?\.pyc$", "", i).replace("/", ".")
            if m in PY_MODULES or m.startswith("encodings") and not SKIP_CODECS.search(m):
                o.writestr(zipfile.ZipInfo(i, (2020, 1, 1, 0, 0, 0)), lib.read(i))
    files = [(n, src.read(n)) for n in PY_FILES] + [("python312.zip", out.getvalue()),
        ("WebView2Loader.dll", webview.read("build/native/x64/WebView2Loader.dll")), ("WebView2-LICENSE.txt", webview.read("LICENSE.txt"))]
    raw = b"".join(struct.pack("<I", len(n)) + n.encode() + struct.pack("<I", len(d)) + d for n, d in files)
    c = lzma.compress(raw, format=lzma.FORMAT_ALONE, filters=[{"id": lzma.FILTER_LZMA1, "preset": 9 | lzma.PRESET_EXTREME, "dict_size": 16 << 20}])
    return c[:5] + struct.pack("<Q", len(raw)) + c[13:]


def tool(name):
    for t in ("x86_64-w64-mingw32-" + name,) + ((name,) if os.name == "nt" else ()):
        if shutil.which(t): return t
    sys.exit(f"{name} not found. Install MinGW-w64, or use: python build.py --bat")


def mac():
    """The Mac app: one program for Apple silicon and Intel, in a disk image. Signed ad hoc, because there is no Apple developer account."""
    run = lambda *a: subprocess.run([str(x) for x in a], check=True)
    version = re.search(r"ভার্সন (\d+\.\d+\.\d+)", read(SRC / "report.html")).group(1); code = SRC / "mac"
    disk = WORK / "disk"; shutil.rmtree(disk, ignore_errors=True); app = disk / "Progotify Storage Chor Finder.app"
    (app / "Contents/MacOS").mkdir(parents=True); res = app / "Contents/Resources"; res.mkdir()
    program = app / "Contents/MacOS/StorageChorFinder"
    run("clang++", "-std=c++17", "-fobjc-arc", "-Os", "-Wall", "-arch", "arm64", "-arch", "x86_64", "-mmacosx-version-min=" + MAC_MIN, code / "main.mm", code / "engine.cpp",
        "-framework", "Cocoa", "-framework", "WebKit", "-framework", "Security", "-framework", "ServiceManagement", "-Wl,-dead_strip", "-o", program)
    run("strip", "-x", program)
    (res / "report.html").write_text(pages("report.html"), encoding="utf-8"); (res / "loading.html").write_text(pages("mac/loading.html"), encoding="utf-8"); (res / "widget.html").write_text(pages("widget.html"), encoding="utf-8")
    shutil.copy(ASSETS / "icon.icns", res); shutil.copy(ROOT / "LICENSE", res)
    with open(app / "Contents/Info.plist", "wb") as f:
        plistlib.dump({"CFBundleName": "Storage Chor Finder", "CFBundleDisplayName": "Progotify Storage Chor Finder", "CFBundleIdentifier": "com.progotify.storage-chor-finder", "CFBundleExecutable": "StorageChorFinder",
            "CFBundlePackageType": "APPL", "CFBundleInfoDictionaryVersion": "6.0", "CFBundleShortVersionString": version, "CFBundleVersion": version, "CFBundleIconFile": "icon", "CFBundleDevelopmentRegion": "bn",
            "LSMinimumSystemVersion": MAC_MIN, "LSApplicationCategoryType": "public.app-category.utilities", "NSHighResolutionCapable": True,
            **{f"NS{x}FolderUsageDescription": "ডেভেলপার ফাইল খুঁজতে আপনার প্রজেক্টের ফোল্ডারগুলো দেখা হবে।" for x in ("Desktop", "Documents", "Downloads")}, "NSHumanReadableCopyright": "Progotify, progotify.com. Free, not for sale."}, f)
    run("codesign", "--force", "--options", "runtime", "--sign", "-", app); run("codesign", "--verify", "--strict", app)
    os.symlink("/Applications", disk / "Applications")
    dmg = DIST / (NAME + "-Mac.dmg"); dmg.unlink(missing_ok=True)
    for i in range(5):                          # the disk image service is sometimes busy for a moment
        if subprocess.run(["hdiutil", "create", "-volname", "Storage Chor Finder", "-srcfolder", str(disk), "-fs", "HFS+", "-format", "ULFO", "-ov", str(dmg)]).returncode == 0: break
        time.sleep(5)
    else: sys.exit("the disk image could not be made")
    if dmg.stat().st_size >= MAX_SIZE: sys.exit(f"{dmg.name} is too big: {dmg.stat().st_size / 1e6:.2f} MB")
    print("built", dmg.relative_to(ROOT), f"{dmg.stat().st_size / 1e6:.2f} MB")


def main():
    WORK.mkdir(exist_ok=True); DIST.mkdir(exist_ok=True)
    if "--mac" in sys.argv: return mac()
    s = script()
    bat = DIST / "storage_chor_finder.bat"
    bat.write_bytes((read(SRC / "head.bat") + s).replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))
    print("built", bat.relative_to(ROOT))
    if "--bat" in sys.argv: return
    (WORK / "payload.bin").write_bytes(MARK + b"\n" + s.encode() + b"\n" + MARK)
    wv = fetch("webview2.zip", WV_URL, WV_SHA256)
    (WORK / "WebView2.h").write_bytes(wv.read("build/native/include/WebView2.h"))
    if os.name != "nt": (WORK / "EventToken.h").write_text("#include <eventtoken.h>\n")      # file names differ in case only
    (WORK / "runtime.bin").write_bytes(runtime(wv))
    for f in (SRC / "app.rc", SRC / "app.manifest", ASSETS / "icon.ico"): shutil.copy(f, WORK)
    exe = DIST / (NAME + ".exe"); lz = ROOT / "third_party" / "lzma"
    subprocess.run([tool("windres"), "app.rc", "-O", "coff", "-o", "app.res"], cwd=WORK, check=True)
    run = lambda *a: subprocess.run([str(x) for x in a], cwd=WORK, check=True)
    run(tool("gcc"), "-municode", "-Os", "-c", SRC / "launcher.c", lz / "LzmaDec.c", f"-I{lz}")
    run(tool("g++"), "-Os", "-fno-exceptions", "-fno-rtti", "-fno-threadsafe-statics", "-c", SRC / "window.cpp", "-I.")
    run(tool("g++"), "-municode", "-s", "-static", "-o", exe, "launcher.o", "window.o", "LzmaDec.o", "app.res", "-lshell32", "-lole32", "-luuid", "-lgdi32", "-ladvapi32")
    if exe.stat().st_size >= MAX_SIZE: sys.exit(f"{exe.name} is {exe.stat().st_size / 1e6:.2f} MB, the limit is {MAX_SIZE / 1e6:.0f} MB")
    print("built", exe.relative_to(ROOT), f"{exe.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__": main()
