import sys, os, marshal, time
from os import scandir
try:
    import ctypes
    _k = ctypes.WinDLL("kernel32", use_last_error=True)
    _g = _k.GetCompressedFileSizeW
    _g.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_ulong)]
    _g.restype = ctypes.c_ulong
    def real_size(p, fallback):
        hi = ctypes.c_ulong(0)
        ctypes.set_last_error(0)
        lo = _g(p, ctypes.byref(hi))
        if lo == 0xFFFFFFFF and ctypes.get_last_error():
            return fallback
        return (hi.value << 32) + lo
except Exception:
    def real_size(p, fallback):
        return fallback

CACHE = frozenset(("cache", "caches", "code cache", "gpucache", "cacheddata", "cache_data", "cachestorage",
    "shadercache", "grshadercache", "graphitedawncache", "dawncache", "dawngraphitecache", "dawnwebgpucache",
    "logs", "log", "crashpad", "crashdumps", "crash reports", "cachedextensionvsixs", "cachedextensions",
    "cachedprofilesdata", "tmp", "temp", "inetcache", "tempstate", "media cache", "media cache files",
    "cache2", "startupcache", "component_crx_cache", "extensions_crx_cache", "optguideondevicemodel", "dxcache", "glcache", "_cacache", "npm-cache", "go-build", "electron-builder", "node-gyp"))
def green(name, path):
    """True for folders that only hold disposable files. name and path in lower case."""
    # server programs may keep real data in ProgramData\\...\\log, so logs there are never called disposable
    return name in CACHE and not (name in ("log", "logs") and "\\programdata\\" in path)
MAXD = 6
BIG = 30 << 20

def scan(stack, owned, budget=6000, tmax=0.12):
    out = {}; big = []; greens = []; denied = 0; n = 0
    t_end = time.perf_counter() + tmax
    while stack:
        path, root, rel, depth, cat = stack.pop()
        size = cnt = 0
        try:
            with scandir(path) as it:
                for e in it:
                    n += 1
                    try:
                        st = e.stat(follow_symlinks=False)
                        at = st.st_file_attributes
                        if at & 0x10:                       # directory
                            if at & 0x400 and (st.st_reparse_tag & 0xFFFF0FFF) != 0x9000001A:
                                continue                    # junction / symlink: counted at its real place
                            p = e.path
                            pl = p[4:].lower()
                            if pl in owned:
                                continue                    # belongs to another entry, queued separately
                            nm = e.name
                            c2 = cat
                            if cat == "data" and green(nm.lower(), pl):
                                c2 = "cache"; greens.append((root, p[4:]))
                            if depth < MAXD:
                                stack.append((p, root, rel + "\\" + nm if rel else nm, depth + 1, c2))
                            else:
                                stack.append((p, root, rel, depth, c2))
                        else:
                            if at & 0x401000:               # cloud-only file, uses no disk
                                continue
                            s = st.st_size
                            if at & 0xA00 and s:            # sparse / compressed
                                s = real_size(e.path, s)
                            s = (s + 4095) & ~4095
                            size += s; cnt += 1
                            if s >= BIG:
                                big.append((root, rel, cat, e.name, s))
                    except OSError:
                        denied += 1
        except OSError:
            denied += 1
        k = (root, rel, cat)
        o = out.get(k)
        if o: o[0] += size; o[1] += cnt
        else: out[k] = [size, cnt]
        if n >= budget or time.perf_counter() > t_end:
            break
    return out, big, stack, denied, n, greens

def serve():
    i = sys.stdin.buffer; o = sys.stdout.buffer
    def rd():
        h = i.read(4)
        if len(h) < 4: return None
        return marshal.loads(i.read(int.from_bytes(h, "little")))
    owned = rd()
    while True:
        t = rd()
        if t is None: return
        b = marshal.dumps(scan(t, owned))
        o.write(len(b).to_bytes(4, "little")); o.write(b); o.flush()
