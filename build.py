"""Builds Progotify Storage Chor Finder.

    python build.py            dist/Progotify-Storage-Chor-Finder.exe  and  dist/storage_chor_finder.bat
    python build.py --bat      only the .bat (needs no compiler; runs with a Python that is already installed)

The .exe needs a MinGW-w64 compiler (gcc + windres). It works on Windows and on Linux.
"""
import base64, hashlib, io, lzma, os, pathlib, re, shutil, struct, subprocess, sys, urllib.request, zipfile

ROOT = pathlib.Path(__file__).resolve().parent
SRC, ASSETS, WORK, DIST = ROOT / "src", ROOT / "assets", ROOT / "build", ROOT / "dist"
NAME = "Progotify-Storage-Chor-Finder"
MARK = b"#PROGOTIFY-" + b"SCRIPT#"          # the launcher looks for this around the script

PY_URL = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip"
PY_SHA256 = "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3"
PY_FILES = ["python.exe", "python312.dll", "python312._pth", "vcruntime140.dll", "_ctypes.pyd", "_socket.pyd", "select.pyd",
            "libffi-8.dll", "LICENSE.txt"]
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


def script():
    """The whole tool as one Python script: scanner + worker + report page."""
    worker, page = read(SRC / "worker.py"), read(SRC / "report.html")
    page = page.replace("/*FONTS*/", fonts()).replace("@@FAV@@", b64("favicon.png")).replace("@@SIG@@", b64("progotify-logo.png"))
    assert "'''" not in worker + page
    s = read(SRC / "scanner.py").replace("@@WORKER@@", worker).replace("@@HTML@@", page)
    compile(s, "storage_chor_finder", "exec")
    assert MARK not in s.encode()
    return s


def runtime():
    """A small part of the official Python for Windows, packed for the .exe."""
    z = WORK / "python-embed.zip"
    if not z.exists():
        print("downloading", PY_URL)
        with urllib.request.urlopen(PY_URL) as r: z.write_bytes(r.read())
    if hashlib.sha256(z.read_bytes()).hexdigest() != PY_SHA256:
        z.unlink(); sys.exit("Python download does not match its expected SHA-256")
    src = zipfile.ZipFile(z); lib = zipfile.ZipFile(io.BytesIO(src.read("python312.zip"))); out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as o:
        for i in sorted(lib.namelist()):
            m = re.sub(r"(/__init__)?\.pyc$", "", i).replace("/", ".")
            if m in PY_MODULES or m.startswith("encodings") and not SKIP_CODECS.search(m):
                o.writestr(zipfile.ZipInfo(i, (2020, 1, 1, 0, 0, 0)), lib.read(i))
    files = [(n, src.read(n)) for n in PY_FILES] + [("python312.zip", out.getvalue())]
    raw = b"".join(struct.pack("<I", len(n)) + n.encode() + struct.pack("<I", len(d)) + d for n, d in files)
    c = lzma.compress(raw, format=lzma.FORMAT_ALONE, filters=[{"id": lzma.FILTER_LZMA1, "preset": 9 | lzma.PRESET_EXTREME, "dict_size": 16 << 20}])
    return c[:5] + struct.pack("<Q", len(raw)) + c[13:]


def tool(name):
    for t in ("x86_64-w64-mingw32-" + name, name):
        if shutil.which(t): return t
    sys.exit(f"{name} not found. Install MinGW-w64, or use: python build.py --bat")


def main():
    WORK.mkdir(exist_ok=True); DIST.mkdir(exist_ok=True)
    s = script()
    bat = DIST / "storage_chor_finder.bat"
    bat.write_bytes((read(SRC / "head.bat") + s).replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))
    print("built", bat.relative_to(ROOT))
    if "--bat" in sys.argv: return
    (WORK / "payload.bin").write_bytes(MARK + b"\n" + s.encode() + b"\n" + MARK)
    (WORK / "runtime.bin").write_bytes(runtime())
    for f in (SRC / "app.rc", SRC / "app.manifest", ASSETS / "icon.ico"): shutil.copy(f, WORK)
    exe = DIST / (NAME + ".exe"); lz = ROOT / "third_party" / "lzma"
    subprocess.run([tool("windres"), "app.rc", "-O", "coff", "-o", "app.res"], cwd=WORK, check=True)
    subprocess.run([tool("gcc"), "-municode", "-Os", "-s", "-static", "-o", str(exe), str(SRC / "launcher.c"), str(lz / "LzmaDec.c"),
                    "-I" + str(lz), "app.res", "-lshell32"], cwd=WORK, check=True)
    print("built", exe.relative_to(ROOT), f"{exe.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__": main()
