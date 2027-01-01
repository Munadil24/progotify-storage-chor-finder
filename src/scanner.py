import sys, os, re, json, time, marshal, threading, subprocess, ctypes, fnmatch, winreg
from collections import defaultdict, deque

WORKER = r'''@@WORKER@@'''   # filled in by build.py from worker.py
HTML = r'''@@HTML@@'''       # filled in by build.py from report.html
LOADING = r'''@@LOADING@@'''  # shown while the first scan runs, when started from the tray
WIDGET = r'''@@WIDGET@@'''   # filled in by build.py from widget.html

_w = {"__name__": "worker"}; exec(WORKER, _w); green = _w["green"]
T0 = time.perf_counter()
SELF = os.path.abspath(os.environ.get("PROGOTIFY_SELF") or sys.argv[0])
env = os.environ
WIN = env.get("SystemRoot", r"C:\Windows")
j = os.path.join
isdir = os.path.isdir

# ------------------------------------------------------------------ admin
def is_admin():
    try: return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception: return False

def elevate():
    f = ctypes.windll.shell32.ShellExecuteW
    f.restype = ctypes.c_ssize_t
    f.argtypes = [ctypes.c_void_p] + [ctypes.c_wchar_p] * 4 + [ctypes.c_int]
    return f(None, "runas", sys.executable, '-I -x "%s" --elevated' % SELF, os.path.dirname(SELF), 1) > 32

def enable_backup_privilege():
    """Lets an admin list folders such as WindowsApps that are normally closed. Read only."""
    try:
        a = ctypes.WinDLL("advapi32"); k = ctypes.WinDLL("kernel32")
        k.GetCurrentProcess.restype = ctypes.c_void_p
        a.OpenProcessToken.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_void_p)]
        class TP(ctypes.Structure):
            _pack_ = 4
            _fields_ = [("n", ctypes.c_ulong), ("luid", ctypes.c_longlong), ("attr", ctypes.c_ulong)]
        a.AdjustTokenPrivileges.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(TP), ctypes.c_ulong, ctypes.c_void_p, ctypes.c_void_p]
        h = ctypes.c_void_p()
        a.OpenProcessToken(k.GetCurrentProcess(), 0x28, ctypes.byref(h))
        l = ctypes.c_longlong()
        a.LookupPrivilegeValueW(None, "SeBackupPrivilege", ctypes.byref(l))
        a.AdjustTokenPrivileges(h, 0, ctypes.byref(TP(1, l.value, 2)), 0, None, None)
    except Exception:
        pass

# ------------------------------------------------------------------ registry helpers
HKLM, HKU = winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_USERS
R = winreg.KEY_READ
def rkey(h, p, f=0):
    try: return winreg.OpenKey(h, p, 0, R | f)
    except OSError: return None
def rsubs(k):
    r = []
    if not k: return r
    try:
        for i in range(winreg.QueryInfoKey(k)[0]):
            r.append(winreg.EnumKey(k, i))
    except OSError: pass
    return r
def rvals(k):
    r = {}
    if not k: return r
    try:
        for i in range(winreg.QueryInfoKey(k)[1]):
            n, v, _ = winreg.EnumValue(k, i); r[n] = v
    except OSError: pass
    return r
REG_BUDGET = [120000]
def rsize(h, p, f=0):
    k = rkey(h, p, f)
    if not k or REG_BUDGET[0] <= 0: return 0
    REG_BUDGET[0] -= 1
    s = 0
    with k:
        for n, v in rvals(k).items():
            s += len(n) * 2 + 24
            if isinstance(v, (bytes, bytearray)): s += len(v)
            elif isinstance(v, str): s += len(v) * 2 + 2
            elif isinstance(v, list): s += sum(len(x) * 2 + 2 for x in v)
            else: s += 8
        for c in rsubs(k):
            s += 80 + len(c) + rsize(h, p + "\\" + c, f)
    return s

# ------------------------------------------------------------------ names
def words(*a): return frozenset(" ".join(a).split())
VENDORS = words("google microsoft adobe mozilla jetbrains bravesoftware apple applecomputer intel nvidia nvidiacorporation amd",
    "oracle java autodesk corel samsung lenovo dell hp asus asustek msi logitech razer valve epicgames ubisoft electronicarts",
    "eagames riotgames rockstargames blizzardentertainment wondershare bytedance tencent alibaba xiaomi huawei cisco vmware",
    "macromedia sony ibm yahoo realtek naver foxitsoftware kingsoft opera operasoftware unity unitytechnologies",
    "blackmagicdesign techsmith malwarebytes piriform avg avast kasperskylab eset programs packages anthropic openai",
    "bluestackssystems tracker nchsoftware nchswiftsound gog gogcom")
GENERIC = VENDORS - words("java opera unity malwarebytes anthropic openai") | words("app application update updater uninstall uninstaller uninst unins000 unins001 setup installer install launcher main",
    "helper common data bin tools software windows program files x64 x86 win64 win32 client icon product maintenancetool",
    "system user users default temp cache config local roaming service manager desktop studio pro free core runtime driver games game media video audio photo music")
_par = re.compile(r"[\(\[].*?[\)\]]")
_ver = re.compile(r"\bv?\d+(?:[._]\d+)+\S*|\bversion\b|\b(?:x64|x86|x86_64|amd64|arm64|win32|win64|64[- ]?bit|32[- ]?bit|user|machine|edition|en-us|bn-bd)\b", re.I)
_tail = re.compile(r"(?:[\s\-_]+\d+)+$")
_np = re.compile(r"[\W_]+")
_upd = re.compile(r"[-_ .]?updater?$", re.I)
_guid = re.compile(r"\{[0-9A-Fa-f\-]{36}\}")
def comp(s): return _np.sub("", s.lower())
def clean(s): return _tail.sub("", _ver.sub(" ", _par.sub(" ", s)).strip(" -_.,"))
def cc(s): return comp(clean(s)) or comp(s)

RUNTIME = re.compile(r"redistributable|visual c\+\+|\.net (core|runtime|host|framework|desktop)|desktop runtime|asp\.net|webview2|directx|"
    r"\bdrivers?\b|chipset|^microsoft edge|^microsoft onedrive$|update health|pc health|update for windows|windows app runtime|bonjour|vulkan run ?time", re.I)

# folders whose name does not resemble the program that fills them.  L Local, R Roaming, W LocalLow, P ProgramData, H home
ALIAS = [
 (r"^google chrome$", "L/google/chrome R/google/chrome L/google/crashreports"),
 (r"^google drive", "L/google/drivefs"),
 (r"^microsoft edge$", "L/microsoft/edge P/microsoft/edge*"),
 (r"^microsoft onedrive", "L/microsoft/onedrive P/microsoft onedrive"),
 (r"visual studio code( \(user\)| \(system\))?$|^microsoft visual studio code", "R/code H/.vscode H/.vscode-shared L/vscode-* L/microsoft/vscode-*"),
 (r"^visual studio (community|professional|enterprise|build)", "L/microsoft/visualstudio* R/microsoft/visualstudio* P/microsoft/visualstudio* H/.nuget L/nuget L/microsoft/vsapplicationinsights L/microsoft/msbuild"),
 (r"^android studio", "H/.android L/android H/.gradle L/google/androidstudio* R/google/androidstudio* H/.kotlin L/kotlin H/.skiko H/.m2"),
 (r"^docker desktop", "L/docker* R/docker* P/docker* H/.docker"),
 (r"^node\.?js", "L/npm-cache R/npm R/npm-cache L/pnpm* L/yarn L/node-gyp L/ms-playwright* H/.npm H/.yarn H/.cache/puppeteer L/electron L/electron-builder L/node L/nvm R/nvm L/corepack H/.expo H/.bun L/prisma-nodejs R/nuxt* L/turbo* H/.cache/prisma"),
 (r"^python \d", "L/pip L/uv R/uv H/.cache/huggingface H/.cache/torch H/.cache/whisper H/.cache/pip H/.conda H/.ipython H/.jupyter R/jupyter H/.matplotlib H/.virtualenvs R/python L/pypa L/pypoetry L/py* H/.keras"),
 (r"^(git|github desktop)\b", "L/githubdesktop R/github?desktop"),
 (r"^flutter", "L/pub H/.pub-cache H/.dart* H/.flutter*"),
 (r"^cursor", "R/cursor H/.cursor* L/cursor*"),
 (r"antigravity", "R/antigravity* H/.antigravity* H/.gemini L/antigravity*"),
 (r"^windsurf", "R/windsurf H/.codeium H/.windsurf"),
 (r"^claude", "R/claude L/anthropicclaude L/claude* H/.claude* P/claude*"),
 (r"^ollama", "H/.ollama L/ollama"),
 (r"^lm ?studio", "H/.lmstudio H/.cache/lm-studio R/lm studio"),
 (r"^windows subsystem for linux|^wsl|^ubuntu", "L/wsl L/lxss"),
 (r"bluestacks", "P/bluestacks* L/bluestacks* H/.bluestacks*"),
 (r"^ldplayer", "R/xuanzhi* R/ldplayer*"),
 (r"^virtualbox|oracle virtualbox|oracle vm virtualbox", "H/.virtualbox P/virtualbox"),
 (r"^zoom", "R/zoom L/zoom"),
 (r"^telegram", "R/telegram desktop"),
 (r"^whatsapp", "R/whatsapp L/whatsapp"),
 (r"^capcut", "L/capcut* R/capcut*"),
 (r"^obs studio", "R/obs-studio P/obs-studio*"),
 (r"^mozilla firefox", "L/mozilla/firefox R/mozilla/firefox P/mozilla*"),
 (r"^brave", "L/bravesoftware/* R/bravesoftware/*"),
 (r"^opera", "R/opera software L/opera software"),
 (r"^epic games launcher", "L/epicgameslauncher L/unrealengine* P/epic"),
 (r"^steam$", "L/steam"),
 (r"^unity hub", "R/unityhub R/unity L/unity L/unityhub* P/unity"),
 (r"^microsoft (365|office)", "L/microsoft/office R/microsoft/office L/microsoft/outlook R/microsoft/outlook R/microsoft/templates L/microsoft/onenote R/microsoft/word R/microsoft/excel P/microsoft/clicktorun R/microsoft/teams"),
 (r"^mongodb compass", "R/mongodb compass L/mongodbcompass"),
 (r"^internet download manager", "R/idm R/dmcache"),
 (r"davinci resolve", "R/blackmagic design P/blackmagic design L/blackmagic design"),
]
ALIAS = [(re.compile(a, re.I), b) for a, b in ALIAS]
# patterns may contain spaces: a new pattern starts at "X/"
ALIAS = [(a, [x.strip().lower() for x in re.split(r"\s+(?=[LRWPH]/)", b)]) for a, b in ALIAS]

# ------------------------------------------------------------------ apps
class App:
    __slots__ = "name ver pub kind rep date ids roots reg locs note guids regname pwa".split()
    def __init__(s, name, kind="app"):
        s.name = name; s.kind = kind; s.ver = s.pub = s.date = s.note = s.regname = ""
        s.rep = 0; s.ids = set(); s.roots = []; s.reg = []; s.locs = []; s.guids = set(); s.pwa = False

apps, by_name = [], {}
owned = {}            # lower path -> root index
roots = []            # (path, app index, category, guess)

def nrm(p):
    p = os.path.expandvars(str(p).strip().strip('"')).replace("/", "\\")
    if p.startswith("\\\\?\\"): p = p[4:]
    return os.path.normpath(p).rstrip("\\") if len(p) > 2 else ""

def users():
    r = []
    base = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\ProfileList"
    k = rkey(HKLM, base, winreg.KEY_WOW64_64KEY)
    for sid in rsubs(k) if k else ():
        if sid.startswith(("S-1-5-21-", "S-1-12-1-")) and not sid.endswith(".bak"):
            p = rvals(rkey(HKLM, base + "\\" + sid, winreg.KEY_WOW64_64KEY)).get("ProfileImagePath")
            if p and isdir(nrm(p)): r.append((sid, nrm(p)))
    me = nrm(env.get("USERPROFILE", ""))
    if me and me.lower() not in {p.lower() for _, p in r}: r.append(("", me))
    return r

def drives():
    r = []
    for c in "CDEFGHIJKLMNOPQRSTUVWXYZAB":
        d = c + ":\\"
        if ctypes.windll.kernel32.GetDriveTypeW(d) == 3: r.append(d)
    return r

USERS = users()
DRIVES = drives()
PF = []
for d in DRIVES:
    for n in ("Program Files", "Program Files (x86)"):
        if isdir(d + n): PF.append(d + n)
for v in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"):
    p = nrm(env.get(v, ""))
    if p and p.lower() not in {x.lower() for x in PF} and isdir(p): PF.append(p)
PD = nrm(env.get("ProgramData", r"C:\ProgramData"))
winl = WIN.lower()

BASES = set()
for p in PF: BASES |= {p, j(p, "Common Files")}
for _, h in USERS:
    BASES |= {h, os.path.dirname(h)} | {j(h, x) for x in ("AppData", r"AppData\Local", r"AppData\Roaming", r"AppData\LocalLow",
        r"AppData\Local\Programs", r"AppData\Local\Temp", r"AppData\Local\Packages", "Desktop", "Downloads", "Documents", "Pictures", "Videos", "Music")}
BASES |= {PD, WIN, j(PD, "Package Cache")}
BASES = {b.lower() for b in BASES} | {d[:2].lower() for d in DRIVES}

def bad_location(p):
    l = p.lower()
    return len(p) < 4 or p[1] != ":" or l in BASES or l == winl or l.startswith(winl + "\\") or "\\package cache" in l \
        or "installshield installation information" in l or "\\windowsapps" in l

def exe_path(s):
    s = str(s or "").strip()
    if "://" in s: return ""
    m = re.match(r'"([^"]+)"', s) or re.match(r"(.+?\.(?:exe|ico|dll))\b", s, re.I)
    return nrm(m.group(1)) if m else ""

def add_uninstall(h, sub, flag, tag):
    k = rkey(h, sub, flag)
    if not k: return
    for kn in rsubs(k):
        q = rkey(h, sub + "\\" + kn, flag)
        if not q: continue
        v = rvals(q)
        name = str(v.get("DisplayName") or "").strip()
        if not name or v.get("SystemComponent") == 1 or v.get("ParentKeyName") or v.get("ReleaseType") in ("Update", "Hotfix", "Security Update"):
            continue
        key = name.lower()
        a = by_name.get(key)
        if not a:
            a = by_name[key] = App(name); apps.append(a)
            if RUNTIME.search(name): a.kind = "sys"
        a.ver = a.ver or str(v.get("DisplayVersion") or "")
        a.pub = a.pub or str(v.get("Publisher") or "").strip()
        a.date = a.date or str(v.get("InstallDate") or "")
        e = v.get("EstimatedSize")
        if isinstance(e, int): a.rep = max(a.rep, e * 1024)
        a.reg.append((tag + "\\" + sub + "\\" + kn, rsize(h, sub + "\\" + kn, flag)))
        g = _guid.search(kn)
        if g: a.guids.add(g.group().upper())
        else: a.regname = re.sub(r"_is1$", "", kn)
        un = str(v.get("UninstallString") or "")
        if re.search(r"--(uninstall-)?app-id", un): a.pwa = True; a.note = "pwa"; continue
        icon, uex = exe_path(v.get("DisplayIcon")), exe_path(un)
        loc = nrm(v.get("InstallLocation") or "")
        if loc.lower().endswith(".exe"): loc = os.path.dirname(loc)
        if loc and not bad_location(loc) and isdir(loc): a.locs.append(loc)
        else:
            for x in (icon, uex):
                b = os.path.basename(x).lower()
                if not x or b in ("msiexec.exe", "rundll32.exe", "cmd.exe", "steam.exe", "winget.exe", "powershell.exe"): continue
                d = os.path.dirname(x)
                while re.match(r"(app-[\d.]+.*|bin|uninstall(er)?|resources?|_?installer|x64|win64)$", os.path.basename(d), re.I): d = os.path.dirname(d)
                if not bad_location(d) and isdir(d): a.locs.append(d); break
        if icon.lower().endswith(".exe"):
            a.ids.add(comp(os.path.splitext(os.path.basename(icon))[0]))

def add_store(sid, home):
    p = (sid + r"_Classes" if sid else ".DEFAULT") + r"\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\Repository\Packages"
    k = rkey(HKU, p)
    if not k and sid:
        p = p.replace("_Classes", r"\Software\Classes", 1); k = rkey(HKU, p)
    if not k: return
    for full in rsubs(k):
        parts = full.split("_")
        if len(parts) < 5 or parts[3]: continue                 # resource / language packs
        v = rvals(rkey(HKU, p + "\\" + full)); base, fam = parts[0], parts[0] + "_" + parts[-1]
        loc = nrm(v.get("PackageRootFolder") or "")
        if not loc or loc.lower().startswith(winl) or re.search(r"VCLibs|NET\.Native|UI\.Xaml|WindowsAppRuntime|WinAppRuntime|DirectXRuntime|Services\.Store\.Engagement", base): continue
        key = "store:" + fam.lower()
        a = by_name.get(key)
        if not a:
            dn = str(v.get("DisplayName") or "")
            if dn.startswith("@"):
                buf = ctypes.create_unicode_buffer(512)
                try: dn = buf.value if ctypes.windll.shlwapi.SHLoadIndirectString(dn, buf, 512, None) == 0 else ""
                except Exception: dn = ""
            if not dn or dn.startswith("ms-resource"):
                dn = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", base.split(".")[-1])
            a = by_name[key] = App(dn); apps.append(a)
            a.ver = parts[1]; a.note = "store"
            if re.match(r"(Microsoft(Windows|Corporation)?|Windows)\.|MicrosoftWindows|MSTeams|Clipchamp", base, re.I): a.kind = "sys"
        i = apps.index(a)
        if isdir(loc): add_root(loc, i, "install")
        d = j(home, r"AppData\Local\Packages", fam)
        if isdir(d): add_root(d, i, "data")

def add_root(path, ai, cat, guess=False):
    k = path.lower()
    if cat == "data" and green(os.path.basename(k), k): cat = "cache"
    if k in owned: return False
    owned[k] = len(roots)
    roots.append((path, ai, cat, guess))
    return True

# ------------------------------------------------------------------ matching folders to apps
idmap = defaultdict(list); pub2 = defaultdict(set); long_ids = []; aliases = []

def build_ids():
    for i, a in enumerate(apps):
        base = clean(a.name); s = a.ids
        s |= {comp(a.name), comp(base)}
        w = base.split()
        pubw = comp(re.split(r"[ ,.]", a.pub)[0]) if a.pub else ""
        if len(w) > 1 and (comp(w[0]) in VENDORS or comp(w[0]) == pubw): s.add(comp(" ".join(w[1:])))
        if a.regname: s.add(cc(a.regname))
        for l in a.locs: s.add(cc(os.path.basename(l)))
        own = comp(a.name)
        a.ids = {x for x in s if len(x) > 1 and (x not in GENERIC or x == own)}
        if a.pwa: a.ids = {comp(a.name)}
        if a.kind == "sys" and a.note != "store": a.ids = {x for x in a.ids if len(x) > 5}
        for x in a.ids:
            idmap[x].append(i)
            if len(x) >= 5 and not a.pwa: long_ids.append((x, i))
        if a.pub:
            p = re.sub(r"\b(inc|llc|ltd|limited|corp|corporation|gmbh|co|pty|s\.?r\.?o|foundation|software|technologies|the)\b\.?", " ", a.pub, flags=re.I)
            for x in {comp(p), comp(a.pub), pubw}:
                if len(x) > 2: pub2[x].add(i)
    for rx, pats in ALIAS:
        for i, a in enumerate(apps):
            if rx.search(a.name) and not a.pwa:
                aliases.extend((p, i) for p in pats); break

def pick(lst, folder):
    if len(lst) == 1: return lst[0]
    f = comp(folder); nums = re.findall(r"\d+", f)
    return max(lst, key=lambda i: (any(n in comp(apps[i].name) for n in nums), apps[i].kind == "app", not apps[i].pwa, bool(apps[i].locs), apps[i].rep))

def find(name):
    n = _upd.sub("", name)
    for c in (comp(n), cc(n)):
        if c in idmap: return pick(idmap[c], name), False
    c = cc(n)
    if len(c) < 5 or c in GENERIC: return None
    best, bl = None, 0
    for x, i in long_ids:
        if c.startswith(x) or x.startswith(c):
            r = min(len(x), len(c)) / max(len(x), len(c))
            if r > bl and r >= .4: best, bl = i, r
    return None if best is None else (best, True)

def alias(key):
    key = key.lower()
    for p, i in aliases:
        if p == key or ("*" in p or "?" in p) and fnmatch.fnmatchcase(key, p): return i

def subdirs(p):
    try:
        with os.scandir(p) as it:
            r = []
            for e in it:
                st = e.stat(follow_symlinks=False)
                if st.st_file_attributes & 0x10 and not st.st_file_attributes & 0x400: r.append(e.name)
            return r
    except OSError: return []

SKIP = {"L": words("temp packages programs microsoft_ history d3dscache connecteddevicesplatform comms publishers placeholdertilelogofolder"),
        "R": words("microsoft_"), "W": words("microsoft"), "H": words("appdata"),
        "P": {"packages", "package cache", "softwaredistribution", "ssh", "usoprivate", "usoshared", "whesvc", "start menu", "templates", "desktop", "documents"},
        "I": {"common files", "windowsapps", "modifiablewindowsapps", "internet explorer", "windowspowershell", "uninstall information",
              "installshield installation information", "reference assemblies", "msbuild", "microsoft update health tools", "system", "services"}, "T": set()}
MSKIP = words("windows windowsapps credentials crypto protect systemcertificates vault inputpersonalization internet clr_v4.0 clr_v4.0_32 clr_v2.0 network tokenbroker") | {"internet explorer", "windows media", "windows sidebar", "media player", "feeds", "gamedvr"}
HOMEX = words("scoop go miniconda3 anaconda3 miniforge3 fvm flutter")

def orphan(label, path, cat, kind="left"):
    a = App(label, kind); apps.append(a); add_root(path, len(apps) - 1, cat)

def assign(letter, base, cat, label, rel="", depth=0, vendor="", keep_orphans=True):
    for name in subdirs(base):
        low = name.lower(); path = j(base, name)
        if path.lower() in owned: continue
        if depth == 0:
            if low in SKIP[letter] or letter == "H" and low[0] != "." and low not in HOMEX: continue
            if letter in "IP" and low.startswith("windows ") and low != "windows kits": continue
        elif vendor == "microsoft" and low in MSKIP: continue
        r = rel + "/" + low
        i = alias(letter + r)
        if i is not None: add_root(path, i, cat); continue
        c = comp(name)
        hit = find(name)
        if hit and not hit[1] and not (c in VENDORS and depth == 0 and any(k.startswith(path.lower() + "\\") for k in owned)):
            add_root(path, hit[0], cat); continue
        if depth == 0 and letter != "T" and (c in VENDORS or c in pub2 or low in (".cache", ".config")):
            assign(letter, path, cat, label + "\\" + name, r, 1, c, keep_orphans); continue
        if hit: add_root(path, hit[0], cat, True); continue
        if depth and len(pub2.get(vendor, ())) == 1:
            add_root(path, next(iter(pub2[vendor])), cat, True); continue
        if not keep_orphans or letter == "P" and vendor == "microsoft": continue
        orphan(label + "\\" + name, path, cat, "sys" if vendor == "microsoft" or c.startswith("microsoft") else "left")

def assign_guid(base, label):
    """Setup files that Windows keeps after installing."""
    if not isdir(base): return
    g2 = {g: i for i, a in enumerate(apps) for g in a.guids}
    for n in subdirs(base):
        m = _guid.search(n)
        if m and m.group().upper() in g2: add_root(j(base, n), g2[m.group().upper()], "inst")
    orphan(label, base, "inst", "sys")

def pack(g):
    h = g.strip("{}").split("-")
    return (h[0][::-1] + h[1][::-1] + h[2][::-1] + "".join(x[1] + x[0] for x in (h[3][i:i+2] for i in (0, 2))) +
            "".join(x[1] + x[0] for x in (h[4][i:i+2] for i in range(0, 12, 2)))).upper()

extra = []                    # (app index, label, bytes, category)
def windows_installer():
    base = j(WIN, "Installer")
    if not isdir(base): return
    f2 = {}
    ud = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Installer\UserData"
    sids = rsubs(rkey(HKLM, ud, winreg.KEY_WOW64_64KEY))
    for i, a in enumerate(list(apps)):
        for g in a.guids:
            pk = pack(g)
            for s in sids:
                k = rkey(HKLM, "%s\\%s\\Products\\%s\\InstallProperties" % (ud, s, pk), winreg.KEY_WOW64_64KEY)
                lp = rvals(k).get("LocalPackage") if k else None
                if lp: f2[os.path.basename(lp).lower()] = i
            for p in (j(base, g), j(base, "$PatchCache$", "Managed", pk)):
                if isdir(p): add_root(p, i, "inst")
    apps.append(App(r"Windows\Installer", "sys")); rest = len(apps) - 1
    n = 0
    try:
        with os.scandir(base) as it:
            for e in it:
                if e.is_file(follow_symlinks=False):
                    s = (e.stat(follow_symlinks=False).st_size + 4095) & ~4095
                    i = f2.get(e.name.lower())
                    if i is None: n += s
                    else: extra.append((i, j(base, e.name), s, "inst"))
    except OSError: pass
    if n: extra.append((rest, base, n, "inst"))

def install_roots():
    pf = sorted([p.lower() for p in PF] + [j(p, "Common Files").lower() for p in PF] +
                [j(h, r"AppData\Local\Programs").lower() for _, h in USERS], key=len, reverse=True)
    lift = {}; under = defaultdict(set)
    for i, a in enumerate(apps):
        for l in a.locs:
            b = next((b for b in pf if l.lower().startswith(b + "\\")), None)
            if b:
                rel = l[len(b) + 1:].split("\\")
                lift[l] = (l[:len(b)], rel)
                under[(b, rel[0].lower())].add(rel[1].lower() if len(rel) > 1 else "")
    pend = []
    for i, a in enumerate(apps):
        for l in a.locs:
            p = l
            if l in lift:
                b, rel = lift[l]
                multi = len(under[(b.lower(), rel[0].lower())] - {""}) > 1
                p = j(b, *rel[:2]) if comp(rel[0]) in VENDORS or multi else j(b, rel[0])
            leaf = cc(os.path.basename(p)); own = cc(a.name)
            score = 2 if leaf == own else 1 if leaf in own or own in leaf else 0
            pend.append((-score, a.kind == "sys", -a.rep, i, p))
    pend.sort()
    for _, _, _, i, p in pend:
        if not add_root(p, i, "install"):
            o = roots[owned[p.lower()]][1]
            if o != i and not apps[i].note: apps[i].note = "shared:" + apps[o].name

# ------------------------------------------------------------------ registry data of each program
REG_SKIP = words("microsoft classes policies wow6432node registeredapplications clients khronos odbc") | {"windows", "wine"}
def reg_match(h, base, flag, tag, depth=0, vendor=""):
    k = rkey(h, base, flag)
    if not k: return
    for n in rsubs(k):
        c = comp(n)
        if depth == 0 and n.lower() in REG_SKIP: continue
        hit = find(n)
        if hit and not hit[1]: i = hit[0]
        elif depth == 0 and (c in VENDORS or c in pub2):
            reg_match(h, base + "\\" + n, flag, tag, 1, c); continue
        elif hit: i = hit[0]
        elif depth and len(pub2.get(vendor, ())) == 1: i = next(iter(pub2[vendor]))
        else: continue
        apps[i].reg.append((tag + "\\" + base + "\\" + n, rsize(h, base + "\\" + n, flag)))
def reg_all():
    try:
        reg_match(HKLM, "SOFTWARE", winreg.KEY_WOW64_64KEY, "HKLM")
        reg_match(HKLM, "SOFTWARE", winreg.KEY_WOW64_32KEY, "HKLM (32-bit)")
        for sid, _ in USERS:
            if sid: reg_match(HKU, sid + r"\Software", 0, "HKU")
    except Exception: pass

# ------------------------------------------------------------------ parallel scan
stats = {"files": 0, "denied": 0}
PROCS = []
trees = defaultdict(lambda: [0, 0]); bigs = []; greens = []
def scan_all():
    trees.clear(); bigs.clear(); greens.clear(); stats.update(files=0, denied=0); PROCS.clear()
    q = deque(("\\\\?\\" + p, i, "", 0, c) for i, (p, _, c, _) in enumerate(roots))
    cond = threading.Condition(); state = {"busy": 0, "dead": 0}
    n = max(2, min(8, os.cpu_count() or 4))
    own = marshal.dumps(frozenset(owned))
    src = WORKER + "\nserve()\n"
    def run():
        batch = None
        try:
            p = subprocess.Popen([sys.executable, "-I", "-S", "-E", "-c", src], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 creationflags=0x08000000)
            PROCS.append(p); send = p.stdin; recv = p.stdout
            send.write(len(own).to_bytes(4, "little")); send.write(own); send.flush()
            while True:
                with cond:
                    while not q and state["busy"]: cond.wait()
                    if not q: cond.notify_all(); break
                    m = min(64, max(1, len(q) // (n * 2)))
                    batch = [q.popleft() for _ in range(m)]
                    state["busy"] += 1
                b = marshal.dumps(batch)
                send.write(len(b).to_bytes(4, "little")); send.write(b); send.flush()
                h = recv.read(4)
                if len(h) < 4: raise EOFError
                out, big, left, den, cnt, gr = marshal.loads(recv.read(int.from_bytes(h, "little")))
                with cond:
                    for k, v in out.items():
                        t = trees[k]; t[0] += v[0]; t[1] += v[1]
                    bigs.extend(big); greens.extend(gr); q.extend(left); batch = None
                    stats["files"] += cnt; stats["denied"] += den; state["busy"] -= 1
                    cond.notify_all()
            send.close(); p.wait()
        except Exception:
            with cond:
                state["dead"] += 1
                if batch: q.extend(batch); state["busy"] -= 1
                cond.notify_all()
    th = [threading.Thread(target=run, daemon=True) for _ in range(n)]
    for t in th: t.start()
    while any(t.is_alive() for t in th):
        for t in th: t.join(0.05)
        print("\r  Scanning...  %s items   %.1fs " % (format(stats["files"], ","), time.perf_counter() - T0), end="", flush=True)
    if q:                                      # every worker died (blocked by antivirus?): finish here
        ns = {}; exec(WORKER, ns); s = list(q)
        while s:
            out, big, s, den, cnt, gr = ns["scan"](s, owned, 10**9, 10**9)
            for k, v in out.items(): t = trees[k]; t[0] += v[0]; t[1] += v[1]
            bigs.extend(big); greens.extend(gr); stats["files"] += cnt; stats["denied"] += den
    print()

# ------------------------------------------------------------------ is it safe to delete?   0 green, 1 yellow, 2 red
SIGS, _si = [], {}
def sg(level, text):
    k = (level, text)
    if k not in _si: _si[k] = len(SIGS); SIGS.append(k)
    return _si[k]
HARDWARE = re.compile(r"\bdrivers?\b|realtek|synaptics|\bintel\b|nvidia|amd software|radeon|chipset|firmware|bluetooth|touchpad|elan |wireless|\bwi-?fi\b", re.I)
KNOWN = {
 "wsl": "ভার্চুয়াল ডিস্ক। মুছলে ভিতরের সব কন্টেইনার, ইমেজ ও ফাইল হারাবে।",
 "user data": "ব্রাউজারের বুকমার্ক, সেভ করা পাসওয়ার্ড ও লগইন এখানে থাকে।",
 "extensions": "ইনস্টল করা এক্সটেনশন। মুছলে আবার ইনস্টল করতে হবে।",
 "indexeddb": "অ্যাপের জমা ডেটা, যেমন চ্যাট বা অফলাইন ফাইল।",
 "local storage": "লগইন ও সেটিংস এখানে থাকে।",
 "localstate": "অ্যাপের মূল ডেটা, যেমন চ্যাট, মিডিয়া ও লগইন।",
 "workspacestorage": "প্রজেক্ট অনুযায়ী এডিটরের সেভ করা অবস্থা ও ইতিহাস।",
 "globalstorage": "এক্সটেনশনের সেটিংস ও লগইন।",
 "avd": "Android ইমুলেটর। মুছলে ইমুলেটর ও তার ভিতরের ডেটা হারাবে।",
 "sdk": "Android অ্যাপ বানাতে লাগে। মুছলে আবার ডাউনলোড করতে হবে।",
 ".gradle": "Android প্রজেক্ট বিল্ড করতে লাগে। মুছলে পরের বিল্ডে আবার ডাউনলোড হবে।",
 ".m2": "Java প্রজেক্টের লাইব্রেরি। মুছলে আবার ডাউনলোড হবে।",
 ".nuget": ".NET প্রজেক্টের লাইব্রেরি। মুছলে আবার ডাউনলোড হবে।",
 ".pub-cache": "Flutter প্যাকেজ ও টুল। মুছলে আবার ডাউনলোড করতে হবে।",
 ".ollama": "ডাউনলোড করা AI মডেল। মুছলে আবার নামাতে হবে।",
 ".lmstudio": "ডাউনলোড করা AI মডেল ও চ্যাট।",
 "huggingface": "ডাউনলোড করা AI মডেল। মুছলে আবার নামাতে হবে।",
 "whisper": "ডাউনলোড করা AI মডেল। মুছলে আবার নামাতে হবে।",
 "ms-playwright": "ব্রাউজার অটোমেশনের জন্য নামানো ব্রাউজার। মুছলে আবার নামাতে হবে।",
 "npm": "npm দিয়ে গ্লোবালি ইনস্টল করা টুল এখানে থাকে।",
}
SECRET = words(".ssh .gnupg .aws .azure .kube")
def classify(a, name, root, cat, parent, path):
    """Signal for one folder. Anything not clearly disposable stays yellow or red."""
    n = name.lower()
    if cat == "reg": return sg(2, "রেজিস্ট্রি। ভুল মুছলে সফটওয়্যার বা Windows-এ সমস্যা হতে পারে।")
    if cat == "inst": return sg(2, "সেটআপের কপি। আপডেট, রিপেয়ার বা আনইনস্টল করতে Windows-এর লাগে।")
    if cat == "temp": return sg(0, "টেম্প ফাইল। সব সফটওয়্যার বন্ধ করে মুছুন, যেটা মুছতে দেবে না সেটা Skip করুন।")
    if parent is not None and SIGS[parent][0] == 0: return parent
    if cat == "cache" or cat == "data" and green(n, path.lower()):
        return sg(0, "ক্যাশ বা লগ। সফটওয়্যারটা বন্ধ করে মুছুন, দরকার হলে নিজেই আবার বানাবে।")
    if n in SECRET: return sg(2, "সার্ভার ও অ্যাকাউন্টের লগইন কী থাকে। মুছলে অ্যাক্সেস হারাবেন।")
    red = parent is not None and SIGS[parent][0] == 2
    if n == "steamapps" and not red: return sg(1, "ইনস্টল করা গেম। Steam থেকে আনইনস্টল করুন।")
    if cat == "data" and n in KNOWN and not red: return sg(1, KNOWN[n])
    if n.endswith((".vhdx", ".vhd", ".vdi", ".vmdk")) and not red: return sg(1, "ভার্চুয়াল ডিস্ক। মুছলে ভিতরের সব ফাইল হারাবে।")
    if parent is not None: return parent
    if a.kind == "sys": return app_signal(a)
    if HARDWARE.search(a.name): return sg(2, "হার্ডওয়্যার ঠিকমতো চালাতে লাগে।")
    if "\\common files\\" in path.lower(): return sg(2, "একাধিক সফটওয়্যার এটা ভাগ করে ব্যবহার করে।")
    if a.kind == "left": return sg(1, "কোন সফটওয়্যারের তা জানা যায়নি। আগে খুলে দেখুন, চিনতে না পারলে রেখে দিন।")
    if cat == "install": return sg(1, "সফটওয়্যারটা চালাতে লাগে। দরকার না হলে আনইনস্টল করুন, হাতে মুছবেন না।")
    return sg(1, "সেটিংস, লগইন বা সেভ করা কাজ থাকতে পারে। মুছলে সেগুলো হারাবে।")
def app_signal(a):
    if a.kind == "sys" and "\\" in a.name: return sg(2, "Windows-এর নিজের ফোল্ডার, হাত দেবেন না।")
    if HARDWARE.search(a.name): return sg(2, "হার্ডওয়্যার ঠিকমতো চালাতে লাগে।")
    if a.kind == "sys": return sg(2, "Windows বা অন্য সফটওয়্যার চালাতে এটা লাগে।")
    return sg(1, "দরকার না হলে Windows Settings > Apps থেকে আনইনস্টল করুন। ফোল্ডার ধরে মুছবেন না।")

META = {}; TOP = []                # TOP: the three biggest programs, for the widget
OPEN = []                     # every folder the report may open, by number
_open = []                    # the same, while a new result is being built
def mark(a, x, path, root, cat, parent):
    if not x["n"]: return
    x["q"] = classify(a, os.path.basename(path) if cat != "reg" else "", root, cat, parent, path)
    if cat != "reg":
        x["x"] = len(_open); _open.append((path, bool(x.get("f"))))
    for y in x["d"]: mark(a, y, path + "\\" + y["n"] if cat != "reg" else "", root, cat, x["q"])

# ------------------------------------------------------------------ result tree
def build():
    _open.clear()
    per = [dict() for _ in roots]              # rel -> node
    cats = [defaultdict(int) for _ in apps]
    def node(ri, rel, cat):
        d = per[ri]; x = d.get(rel)
        if x is None:
            x = d[rel] = {"n": rel.rsplit("\\", 1)[-1] if rel else roots[ri][0], "s": 0, "c": 0, "k": cat, "d": []}
            if rel: node(ri, rel.rsplit("\\", 1)[0] if "\\" in rel else "", roots[ri][2])["d"].append(x)
        return x
    for (ri, rel, cat), (s, c) in sorted(trees.items(), key=lambda t: len(t[0][1])):
        x = node(ri, rel, cat)
        if s > x["s"]: x["k"] = cat
        x["s"] += s; x["c"] += c
        cats[roots[ri][1]][cat] += s
    for ri, rel, cat, nm, s in bigs:
        node(ri, rel, cat)["d"].append({"n": nm, "s": s, "c": 1, "k": cat, "d": [], "f": 1})
    def roll(x):
        own = x["s"]; ds = x["d"]
        filed = sum(y["s"] for y in ds if y.get("f")); nf = sum(1 for y in ds if y.get("f"))
        for y in ds:
            if not y.get("f"): roll(y)
        x["s"] = own + sum(y["s"] for y in ds if not y.get("f"))
        x["c"] += sum(y["c"] for y in ds if not y.get("f"))
        x["o"] = [own - filed, x["c"] - sum(y["c"] for y in ds)]
    def prune(x, lim):
        ds = sorted(x["d"], key=lambda y: -y["s"])
        keep = [y for y in ds if y["s"] >= lim][:40]
        rs = x["s"] - sum(y["s"] for y in keep); rc = x["c"] - sum(y["c"] for y in keep)
        x.pop("o", None)
        for y in keep: prune(y, lim)
        if keep and rs > 0: keep.append({"n": "", "s": rs, "c": rc, "k": x["k"], "d": []})
        x["d"] = keep
    res = []
    per_app = defaultdict(list)
    for ri, d in enumerate(per):
        if "" in d:
            x = d[""]; roll(x)
            if roots[ri][3]: x["g"] = 1
            x["rc"] = roots[ri][2]
            if x["s"]: per_app[roots[ri][1]].append(x)
    for i, l, s, c in extra:
        per_app[i].append({"n": l, "s": s, "c": 1, "k": c, "d": [], "f": 1}); cats[i][c] += s
    for i, a in enumerate(apps):
        ns = per_app[i]
        reg = {}
        for p, s in a.reg: reg[p] = max(reg.get(p, 0), s)
        rs = sum(reg.values())
        if rs:
            ns.append({"n": "Registry", "s": rs, "c": len(reg), "k": "reg",
                       "d": [{"n": p, "s": s, "c": 1, "k": "reg", "d": [], "f": 1} for p, s in sorted(reg.items(), key=lambda t: -t[1])][:40]})
            cats[i]["reg"] += rs
        tot = sum(x["s"] for x in ns)
        if a.kind != "app" and tot < (1 << 20) and (a.kind == "left" or a.name.count("\\")): continue
        for x in ns: prune(x, max(256 << 10, tot // 400)) if x["k"] != "reg" else None
        ns.sort(key=lambda x: -x["s"])
        for x in ns: mark(a, x, x["n"], x["n"], x.pop("rc", x["k"]), None)
        go = next((x["x"] for x in ns if x["k"] == "install" and "x" in x), next((x["x"] for x in ns if "x" in x), -1))
        res.append({"u": i, "q": ns[0]["q"] if a.kind == "left" and ns else app_signal(a), "x": go, "n": a.name, "v": a.ver, "p": a.pub, "t": a.kind, "r": a.rep, "s": tot, "k": dict(cats[i]), "d": ns, "i": a.note, "w": a.date})
    res.sort(key=lambda x: -x["s"])
    META["gen"] = META.get("gen", 0) + 1; OPEN[:] = _open       # app and folder numbers belong to this scan only
    return res

def human(b):
    for u in ("B", "KB", "MB", "GB"):
        if b < 1024: return "%.*f %s" % (0 if u in "BKB" else 1 if u == "MB" else 2, b, u)
        b /= 1024
    return "%.2f TB" % b

def pack_data(res):
    TOP[:] = [{"n": a["n"], "s": a["s"]} for a in sorted((a for a in res if a["t"] == "app"), key=lambda a: -a["s"])[:3]]
    return json.dumps(dict(META, apps=res, files=stats["files"], denied=stats["denied"], sig=SIGS, when=time.strftime("%d-%m-%Y %H:%M")),
                      separators=(",", ":")).replace("<", "\\u003c")
def page(res): return HTML.replace("/*DATA*/null", pack_data(res))
def save(html):
    for d in (os.path.dirname(SELF), env.get("TEMP", ".")):
        try:
            out = j(d, "App_Size_Report.html")
            with open(out, "w", encoding="utf-8") as f: f.write(html)
            return out
        except OSError: pass

# ------------------------------------------------------------------ cleaning (only green folders, only on request)
DAY = 86400
OWN = os.path.dirname(sys.executable).lower()
def targets():
    """Green folders by app number: caches and logs found by the scan, and temp folders."""
    t = defaultdict(list)
    for p, ai, cat, _ in roots:
        if cat in ("cache", "temp"): t[ai].append((p, cat))
    for ri, p in greens: t[roots[ri][1]].append((p, "cache"))
    return {ai: [x for x in l if allowed(*x)] for ai, l in t.items()}

def allowed(p, cat):
    """Second, independent check made again right before deleting."""
    l = os.path.normpath(p).lower(); b = os.path.basename(l)
    temps = [j(WIN, "Temp").lower()] + [j(h, r"AppData\Local\Temp").lower() for _, h in USERS]
    if cat == "temp": return any(l == t or l.startswith(t + "\\") for t in temps)
    homes = [h.lower() for _, h in USERS]
    inside = l.startswith(PD.lower() + "\\") or any(l.startswith(h + "\\appdata\\") or l.startswith(h + "\\.") for h in homes)
    return cat == "cache" and inside and l not in BASES and green(b, l) and not any(x in l.split("\\") for x in SECRET)

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.CreateFileW.restype = ctypes.c_void_p
_k32.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_void_p]
_k32.CloseHandle.argtypes = [ctypes.c_void_p]
_k32.GetFinalPathNameByHandleW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_ulong, ctypes.c_ulong]
def hold(p):
    """Open a folder so nobody can swap it for a link while we work in it. None if it is a link or not where it claims to be."""
    h = _k32.CreateFileW(p, 0x81, 3, None, 3, 0x02200000, None)
    if h in (None, ctypes.c_void_p(-1).value): return None
    b = ctypes.create_unicode_buffer(33000)
    n = _k32.GetFinalPathNameByHandleW(h, b, 33000, 0)
    if not n or b.value.lower() != p.lower() or os.lstat(p).st_file_attributes & 0x400:
        _k32.CloseHandle(h); return None
    return h

LINKS = (0xA0000003, 0xA000000C, 0xA000001D)               # junction, symlink, symlink made by WSL
def sweep(p, temp, dry, st, all_=False, shared=False):
    """Delete the files inside p (p itself stays). st: bytes, files, skipped.
    all_: links go too, as links. shared: files may also exist elsewhere under another name (pnpm), those free nothing."""
    h = hold(p)
    if h is None: st[2] += 1; return
    try:
        try:
            with os.scandir(p) as it: es = list(it)
        except OSError: st[2] += 1; return
        now = time.time()
        for e in es:
            try:
                s = e.stat(follow_symlinks=False); at = s.st_file_attributes
                if all_ and at & 0x400 and s.st_reparse_tag in LINKS:
                    if not dry: (os.rmdir if at & 0x10 else os.remove)(e.path)       # what it points to stays
                    continue
                if at & 0x401400: continue                          # links and cloud files are never touched
                fresh = temp and now - max(s.st_mtime, s.st_ctime) < DAY
                if at & 0x10:
                    if not all_ and e.path[4:].lower() in owned: continue
                    sweep(e.path, temp, dry, st, all_, shared)
                    if not dry and not fresh:
                        try: os.rmdir(e.path)
                        except OSError: pass                        # not empty: something was kept
                    continue
                if fresh: continue
                z = s.st_size
                if at & 0xA00 and z: z = _w["real_size"](e.path, z)
                z = (z + 4095) & ~4095
                if shared and z and os.lstat(e.path).st_nlink > 1: z = 0
                if not dry:
                    try: os.remove(e.path)
                    except PermissionError:
                        if not at & 1: raise
                        os.chmod(e.path, 0o666); os.remove(e.path)
                st[0] += z; st[1] += 1
            except FileNotFoundError: pass
            except OSError: st[2] += 1                              # in use: leave it
    finally: _k32.CloseHandle(h)

def processes():
    """(pid, path) of the programs in the person's own session. Windows services run in session 0 and are left out:
    they do not use the person's caches, and many never stop, so they must not block cleaning."""
    ids = (ctypes.c_ulong * 16384)(); n = ctypes.c_ulong(); sess = ctypes.c_ulong()
    _k32.OpenProcess.restype = ctypes.c_void_p
    _k32.QueryFullProcessImageNameW.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_wchar_p, ctypes.c_void_p]
    if not _k32.K32EnumProcesses(ids, ctypes.sizeof(ids), ctypes.byref(n)): return
    mine = ctypes.c_ulong(); _k32.ProcessIdToSessionId(os.getpid(), ctypes.byref(mine))
    for pid in ids[:n.value // 4]:
        if not pid or pid == os.getpid() or not _k32.ProcessIdToSessionId(pid, ctypes.byref(sess)) or sess.value == 0 != mine.value: continue
        h = _k32.OpenProcess(0x1000, 0, pid)
        if not h: continue
        b = ctypes.create_unicode_buffer(2048); c = ctypes.c_ulong(2048)
        ok = _k32.QueryFullProcessImageNameW(h, 0, b, ctypes.byref(c)); _k32.CloseHandle(h)
        x = b.value
        if ok and x.lower() != SELF.lower() and not x.lower().startswith(OWN + "\\"): yield pid, x

def owner(path):
    """The app whose folder a program runs from. Only the folder counts: another program may well have the same name."""
    d = os.path.dirname(path.lower())
    while len(d) > 3:
        if d in owned: return roots[owned[d]][1] if owned[d] >= 0 else None
        d = os.path.dirname(d)

def running():
    """Apps that are open right now: number -> [(pid, path)]."""
    r = defaultdict(list)
    for pid, x in processes():
        ai = owner(x)
        if ai is None and not x.lower().startswith(winl + "\\"):       # an app whose folder is not known: fall back to its name
            l = [i for i in idmap.get(comp(os.path.splitext(os.path.basename(x))[0]), ()) if not any(c == "install" and a == i for _, a, c, _ in roots)]
            ai = l[0] if len(l) == 1 else None
        if ai is not None and not apps[ai].pwa: r[ai].append((pid, x))
    return r

_u32 = ctypes.WinDLL("user32"); _ENUM = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)
_u32.IsWindowVisible.argtypes = [ctypes.c_void_p]; _u32.GetWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint]; _u32.GetWindow.restype = ctypes.c_void_p
_u32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.c_void_p]; _u32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
_u32.EnumWindows.argtypes = [_ENUM, ctypes.c_void_p]
def windows_of(pids):
    r = []
    def each(h, _):
        p = ctypes.c_ulong(); _u32.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value in pids and _u32.IsWindowVisible(h) and not _u32.GetWindow(h, 4): r.append((h, p.value))
        return 1
    _u32.EnumWindows(_ENUM(each), None)
    return r

def open_now():
    """For the report: which apps are open, through which programs, and whether they show a window."""
    r = running(); seen = {p for _, p in windows_of({p for l in r.values() for p, _ in l})}
    return {ai: {"exe": sorted({os.path.basename(x) for _, x in l}, key=str.lower)[:4], "win": any(p in seen for p, _ in l)} for ai, l in r.items()}

def close_app(ai, force):
    """Ask an app to close as if its X was pressed. Only with force, which the person confirms, end what is left."""
    l = running().get(ai, ())
    if force:
        _k32.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        for pid, x in l:
            h = _k32.OpenProcess(0x1001, 0, pid)
            if not h: continue
            b = ctypes.create_unicode_buffer(2048); c = ctypes.c_ulong(2048)
            if _k32.QueryFullProcessImageNameW(h, 0, b, ctypes.byref(c)) and b.value == x: _k32.TerminateProcess(h, 1)   # still the same program
            _k32.CloseHandle(h)
    else:
        for h, _ in windows_of({p for p, _ in l}): _u32.PostMessageW(h, 0x10, 0, 0)
    for _ in range(12 if l else 0):
        time.sleep(.5)
        if ai not in running(): return True
    return not l

def free_space(drive=WIN[:3]):
    f = ctypes.c_ulonglong()
    ctypes.windll.kernel32.GetDiskFreeSpaceExW(ctypes.c_wchar_p(drive), ctypes.byref(f), None, None)
    return f.value

def disk():
    n = ctypes.c_ulonglong(); ctypes.windll.kernel32.GetDiskFreeSpaceExW(ctypes.c_wchar_p(WIN[:3]), None, ctypes.byref(n), None)
    return {"n": WIN[:2].upper(), "free": free_space(), "size": n.value, "top": TOP}

def in_parallel(jobs, fn):
    q = deque(jobs); lk = threading.Lock()
    def run():
        while True:
            with lk:
                if not q: return
                x = q.popleft()
            try: fn(x)
            except Exception: pass
    th = [threading.Thread(target=run, daemon=True) for _ in range(min(8, len(q)) or 1)]
    for t in th: t.start()
    for t in th: t.join()

def plan():
    t = targets(); st = {ai: [0, 0, 0] for ai in t}; run = open_now(); lk = threading.Lock()
    def one(x):
        s = [0, 0, 0]; sweep("\\\\?\\" + x[1][0], x[1][1] == "temp", True, s)
        with lk:
            for i in range(3): st[x[0]][i] += s[i]
    in_parallel([(ai, x) for ai, l in t.items() for x in l], one)
    r = [{"u": ai, "n": apps[ai].name, "z": s[0], "c": s[1], "run": run.get(ai)} for ai, s in st.items() if s[0] >= 1 << 20]
    return {"items": sorted(r, key=lambda x: -x["z"]), "free": free_space()}

CLEAN = {"state": "idle"}
BUSY = ("scan", "run", "rescan", "refresh", "dev")
_clean = threading.Lock()
USING = [0]                   # requests that are reading the lists right now
def tally(d, work):
    """Runs work(st) and adds the result to d; while it runs, the page can see how far it is."""
    s = [0, 0, 0]; top = threading.Event(); live = CLEAN["live"]
    def tick():
        while not top.wait(.25): live[id(s)] = s[0]
    live[id(s)] = 0; t = threading.Thread(target=tick, daemon=True); t.start()
    try: work(s)
    finally:
        top.set(); t.join()
        with _clean: live.pop(id(s), None); d["z"] += s[0]; d["c"] += s[1]; d["s"] += s[2]

def clean_run(want):
    try:
        t = targets(); run = running(); per = {}; before = free_space()
        for ai in want:
            if ai in t: per[ai] = {"n": apps[ai].name, "z": 0, "c": 0, "s": 0, "run": ai in run}
        CLEAN.update(items=per, before=before)
        def one(x):
            ai, (p, cat) = x
            if allowed(p, cat): tally(per[ai], lambda s: sweep("\\\\?\\" + p, cat == "temp", False, s))
        CLEAN["live"] = {}
        in_parallel([(ai, x) for ai in per if not per[ai]["run"] for x in t[ai]], one)
        CLEAN.update(state="rescan", after=free_space())
        scan_all(); res = build(); CLEAN["data"] = pack_data(res); save(page(res))
        CLEAN["state"] = "done"
    except Exception as e:
        CLEAN.update(state="error", msg=str(e)[:200])
def progress():
    p = list(CLEAN.get("items", {}).values())
    return {"state": CLEAN["state"], "gen": META.get("gen", 0), "z": sum(x["z"] for x in p) + sum(list(CLEAN.get("live", {}).values())), "items": p,
            "files": stats["files"], "before": CLEAN.get("before", 0), "after": CLEAN.get("after", 0)}

# ------------------------------------------------------------------ for developers: what a project's own tools can make again
WEB = words(".next .nuxt .output .svelte-kit .turbo .parcel-cache .angular .vite .astro .docusaurus")
LOOSE = words("build dist out coverage")                  # people also keep their own files under these names
NOTOP = frozenset(("windows", "windows.old", "program files", "program files (x86)", "programdata", "msocache", "recovery", "perflogs", "config.msi", "xboxgames"))
there = os.path.exists
def off_limits(parent, name):
    """Folders the search never enters: hidden ones, programs, Windows itself, OneDrive."""
    n = name.lower(); p = j(parent, name).lower()
    return (n[0] in ".$" or n in ("node_modules", "appdata", "application data", "windowsapps", "steamapps", "system volume information") or n.startswith("onedrive")
            or os.path.dirname(parent) == parent and n in NOTOP or p in owned or p in [x.lower() for x in [WIN, PD, *PF]])

def slurp(p):
    try:
        with open(p, "rb") as f: return f.read()
    except OSError: return None

def saved_in_git(top):
    """Every file git keeps for this repository and all folders above them, in lower case, from .git/index. None: cannot tell for certain."""
    g = j(top, ".git")
    try:
        if not isdir(g):                                    # a worktree or submodule: the file says where the real folder is
            s = (slurp(g) or b"").decode("utf-8")
            if not s.startswith("gitdir: "): return None
            g = os.path.normpath(j(top, s[8:].strip()))
        l = os.listdir(g)
        if any(x.startswith("sharedindex.") for x in l): return None
        if "index" not in l: return set()                   # nothing was ever added
        s = slurp(j(g, "index")); num = lambda i, n: int.from_bytes(s[i:i + n], "big")
        if not s or s[:4] != b"DIRC" or num(4, 4) not in (2, 3): return None
        r = set(); at = 12
        for _ in range(num(8, 4)):
            if at + 64 > len(s): return None
            flags = num(at + 60, 2); a = at + (64 if flags & 0x4000 else 62); e = s.index(b"\0", a)
            if min(e - a, 0xFFF) != flags & 0xFFF: return None
            p = s[a:e].decode("utf-8").lower().rstrip("/")
            while p and p not in r: r.add(p); p = p.rpartition("/")[0]
            at += (a - at + e - a + 8) & ~7
        return r
    except (OSError, ValueError): return None

def ignored(project, top, name):
    """Does a .gitignore of the project name this folder? Only plain lines count, such as build, /build/ or packages/a/dist."""
    dirs = [project]; yes = False
    while len(dirs[-1]) > len(top): dirs.append(os.path.dirname(dirs[-1]))
    for d in reversed(dirs):
        rel = os.path.relpath(j(project, name), d).replace(os.sep, "/")
        for l in (slurp(j(d, ".gitignore")) or b"").decode("utf-8", "replace").lstrip("\ufeff").split("\n"):
            l = l.rstrip(); no = l.startswith("!"); l = l[no:]
            if l.startswith("**/"): l = l[3:]
            l = re.sub(r"/\*{0,2}$", "", l)
            if l in (name, rel, "/" + rel): yes = not no
            elif no and l.startswith((name + "/", rel + "/", "/" + rel + "/")): return False    # something inside is kept on purpose
    return yes

def junk(p, seen=None):
    """The one place that decides whether a project folder may be removed: "pkg", "venv", "build", or None. The file that can
    make it again must lie next to it, and nothing in it may be saved in git. seen: what was already read during one search."""
    up, n = os.path.split(p); by = lambda *l: any(there(j(up, f)) for f in l); has = lambda f: there(j(p, f)); loose = False
    if os.path.normpath(p) != p or not os.path.isabs(p): return None
    if n == "node_modules" and by("package.json"): k = "pkg"
    elif n == "vendor" and by("composer.json") and has("autoload.php"): k = "pkg"
    elif n == "Pods" and by("Podfile"): k = "pkg"
    elif n in (".venv", "venv", "env") and has("pyvenv.cfg") and by("requirements.txt", "pyproject.toml", "setup.py", "Pipfile"): k = "venv"
    elif n == ".tox" and by("tox.ini"): k = "build"
    elif n in WEB and by("package.json"): k = "build"
    elif n == "target" and (by("Cargo.toml") and (has("CACHEDIR.TAG") or has(".rustc_info.json")) or by("pom.xml")): k = "build"
    elif n in ("build", ".gradle", ".cxx") and by("build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts"): k = "build"
    elif n in ("build", ".dart_tool") and by("pubspec.yaml"): k = "build"
    elif n == ".build" and by("Package.swift"): k = "build"
    elif n == "obj" and has("project.assets.json"): k = "build"                              # .NET; bin is left out, programs keep their data there
    elif n.startswith(("build", "cmake-build")) and has("CMakeCache.txt") and by("CMakeLists.txt"): k = "build"
    elif n in LOOSE and by("package.json"): k = "build"; loose = True
    else: return None
    low = p.lower() + os.sep
    try:
        if not isdir(p) or os.lstat(p).st_file_attributes & 0x400 or has(".git"): return None
    except OSError: return None
    if low[:-1] in owned or any(o.startswith(low) for o in list(owned)) or SELF.lower().startswith(low) or sys.executable.lower().startswith(low): return None
    d = up; top = None
    while True:
        if top is None and there(j(d, ".git")): top = d
        a, b = os.path.split(d)
        if not b: break
        if off_limits(a, b): return None
        d = a
    if top:
        seen = {} if seen is None else seen
        if top not in seen: seen[top] = saved_in_git(top)
        s = seen[top]; rel = os.path.relpath(p, top).replace(os.sep, "/").lower()
        if s is None or rel in s: return None
        if not rel.isascii() and any(x.rpartition("/")[2] == n.lower() for x in s): return None  # accents can be written in two ways, so only the name is compared
    if loose and not ignored(up, top or up, n): return None
    return k

def discard(p, dry, st, seen=None):
    """Removes the folder itself too. A link in it is removed as a link; what it points to is never touched."""
    if not junk(p, seen): st[2] += 1; return
    sweep("\\\\?\\" + p, False, dry, st, True, there(j(p, ".pnpm")))
    if not dry:
        try: os.rmdir("\\\\?\\" + p)
        except OSError: pass

_nt = ctypes.WinDLL("ntdll"); _nt.NtQueryInformationProcess.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p]
_k32.ReadProcessMemory.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p]
def cwd_of(pid):
    """The folder a program works in, "" if Windows does not tell. Read only."""
    if ctypes.sizeof(ctypes.c_void_p) != 8: return ""
    _k32.OpenProcess.restype = ctypes.c_void_p; h = _k32.OpenProcess(0x410, 0, pid)
    if not h: return ""
    def rd(at, n):
        b = ctypes.create_string_buffer(n)
        if not at or not _k32.ReadProcessMemory(h, at, b, n, None): raise OSError
        return b.raw
    num = lambda b: int.from_bytes(b, "little")
    try:
        i = (ctypes.c_size_t * 6)()
        if _nt.NtQueryInformationProcess(h, 0, i, ctypes.sizeof(i), None): return ""
        s = rd(num(rd(i[1] + 0x20, 8)) + 0x38, 16)
        return rd(num(s[8:]), num(s[:2])).decode("utf-16-le").rstrip("\\") if num(s[:2]) else ""
    except (OSError, ValueError): return ""
    finally: _k32.CloseHandle(h)

SHELLS = words("cmd.exe powershell.exe pwsh.exe windowsterminal.exe openconsole.exe conhost.exe bash.exe wsl.exe explorer.exe")
def at_work(): return [(x, cwd_of(pid)) for pid, x in processes()]
def busy_in(l, p):
    """Programs that work in the project right now, such as a dev server. A terminal that merely stands there does not count."""
    d = os.path.dirname(p).lower().rstrip(os.sep) + os.sep; r = set()
    for x, c in l:
        n = os.path.basename(x)
        if x.lower().startswith(d) or (c.lower() + os.sep).startswith(d) and n.lower() not in SHELLS: r.add(n)
    return sorted(r, key=str.lower)

# ------------------------------------------------------------------ start with Windows (off until the person ticks it in the widget)
RUN = r"Software\Microsoft\Windows\CurrentVersion"; RUN_NAME = "ProgotifyStorageChorFinder"; NOTE = r"Software\Progotify\StorageChorFinder"
KEPT = j(env.get("LOCALAPPDATA", WIN), "ProgotifyStorageChorFinder"); KEPT_EXE = j(KEPT, "Progotify-Storage-Chor-Finder.exe")
def version(s): return [int(x) for x in re.findall(r"\d+", s or "")[:4]]
def keep():
    """Puts a copy of the .exe in a folder of its own, so the icon still works when the download is deleted. Gives the one to start."""
    if SELF.lower() == KEPT_EXE.lower(): return SELF
    new = KEPT_EXE + ".new"; note = j(KEPT, "version.txt"); mine = re.search(r"ভার্সন ([\d.]+)", HTML).group(1)
    try:
        os.makedirs(KEPT, exist_ok=True)
        if os.path.realpath(KEPT).lower() != j(os.path.realpath(os.path.dirname(KEPT)), os.path.basename(KEPT)).lower(): return SELF     # a link to somewhere else
        b = slurp(SELF); had = (slurp(note) or b"").decode("utf-8", "replace")
        if os.path.isfile(KEPT_EXE) and (version(had) > version(mine) or slurp(KEPT_EXE) == b): return KEPT_EXE
        if os.path.lexists(new): os.remove(new)
        with open(new, "xb") as f: f.write(b)
        os.replace(new, KEPT_EXE)
        with open(note, "w", encoding="utf-8") as f: f.write(mine)
        return KEPT_EXE
    except (OSError, TypeError): return KEPT_EXE if os.path.isfile(KEPT_EXE) else SELF
def unkeep():
    if SELF.lower() == KEPT_EXE.lower(): return                 # running from it
    for n in (os.path.basename(KEPT_EXE), "version.txt", "App_Size_Report.html"):
        try: os.remove(j(KEPT, n))
        except OSError: pass
    try: os.rmdir(KEPT)
    except OSError: pass
def login_state(want=None, later=False):
    """on: the .exe waits in the tray after sign-in, without admin rights, and scans only when its icon is clicked."""
    try:
        w = ctypes.WinDLL("wtsapi32"); b = ctypes.c_wchar_p(); n = ctypes.c_ulong()
        w.WTSQuerySessionInformationW.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]; w.WTSFreeMemory.argtypes = [ctypes.c_void_p]
        me = w.WTSQuerySessionInformationW(None, 0xFFFFFFFF, 5, ctypes.byref(b), ctypes.byref(n)) and (b.value or "").lower() == env.get("USERNAME", "").lower()
        w.WTSFreeMemory(b)
    except Exception: me = False
    if not me or not os.environ.get("PROGOTIFY_EVENT") or not SELF.lower().endswith(".exe"): return {"on": False, "no": True}    # another person's admin account, or not the .exe
    off = RUN + r"\Explorer\StartupApproved\Run"        # where Task Manager notes what it has switched off
    try:
        if want is not None or later:                           # the question is not asked again
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, NOTE, 0, winreg.KEY_SET_VALUE) as k: winreg.SetValueEx(k, "Asked", 0, winreg.REG_DWORD, 1)
        if want:
            cmd = '"%s" --tray' % keep()
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN + r"\Run", 0, winreg.KEY_SET_VALUE) as k: winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, cmd)
        if want is not None:
            for p in (off,) if want else (off, RUN + r"\Run"):
                try:
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, p, 0, winreg.KEY_SET_VALUE) as k: winreg.DeleteValue(k, RUN_NAME)
                except FileNotFoundError: pass
        stop = rvals(rkey(winreg.HKEY_CURRENT_USER, off)).get(RUN_NAME)
        if want is False: unkeep()
        on = rvals(rkey(winreg.HKEY_CURRENT_USER, RUN + r"\Run")).get(RUN_NAME) in ['"%s" --tray' % x for x in (SELF, KEPT_EXE)] and not (stop and stop[0] & 1)
        return {"on": on, "ask": not on and not rvals(rkey(winreg.HKEY_CURRENT_USER, NOTE)).get("Asked")}
    except OSError: return {"on": False}

DEV = {"gen": 0, "l": None}
def dev_find():
    try:
        l = []; seen = {}
        def walk(p, depth):                                     # gives back when something in it was last edited
            new = 0; dirs = []; mine = []
            try:
                with os.scandir(p) as it:
                    for e in it:
                        stats["files"] += 1
                        try: s = e.stat(follow_symlinks=False)
                        except OSError: continue
                        if s.st_file_attributes & 0x441400: continue        # links and cloud files
                        if s.st_file_attributes & 0x10: dirs.append(e.name)
                        elif e.name.lower() not in ("desktop.ini", "thumbs.db"): new = max(new, s.st_mtime)
            except OSError: return 0
            for n in dirs:
                q = j(p, n); k = junk(q, seen)
                if k: mine.append({"p": q, "k": k, "st": [0, 0, 0]}); continue
                if depth > 16 or off_limits(p, n) or any(there(j(q, x)) for x in ("pyvenv.cfg", "conda-meta", r"bin\flutter.bat")): continue    # installed tools, not projects
                new = max(new, walk(q, depth + 1))
            for x in mine: x["t"] = new
            l.extend(mine); return new
        for d in DRIVES: walk(d, 0)
        def size(x): discard(x["p"], True, x["st"], seen); stats["files"] += x["st"][1]
        in_parallel(l, size)
        DEV["l"] = sorted((x for x in l if x["st"][0] >= 1 << 20), key=lambda x: -x["st"][0]); DEV["gen"] += 1
        CLEAN["state"] = "done"
    except Exception as e: CLEAN.update(state="error", msg=str(e)[:200])

def dev_list():
    l = DEV["l"]; on = at_work(); now = time.time()
    return {"gen": DEV["gen"], "items": [{"n": x["p"], "k": x["k"], "z": x["st"][0], "c": x["st"][1], "d": max(0, int((now - x["t"]) // DAY)) if x["t"] else -1, "run": busy_in(on, x["p"])} for x in l]}

def dev_clean(want):
    try:
        l = DEV["l"]; ds = sorted({l[i]["p"][:3] for i in want}); per = {i: {"n": l[i]["p"], "z": 0, "c": 0, "s": 0, "run": False} for i in want}
        CLEAN.update(items=per, before=sum(map(free_space, ds)), live={})
        for i in want:
            p = l[i]["p"]
            if busy_in(at_work(), p): per[i]["run"] = True
            else: tally(per[i], lambda s: discard(p, False, s))
        DEV["l"] = None; CLEAN.update(state="done", after=sum(map(free_space, ds)))
    except Exception as e: CLEAN.update(state="error", msg=str(e)[:200])

REG = {}
def measure():
    """Find every installed program and its folders from nothing, then measure them. Runs at the start and on refresh."""
    if REG.get("t"):                            # an earlier registry count that is still going must not write into the new lists
        REG_BUDGET[0] = 0; REG["t"].join()
    for x in (apps, by_name, owned, roots, idmap, pub2, long_ids, aliases, extra, trees, bigs, greens): x.clear()
    REG_BUDGET[0] = 120000; stats.update(files=0, denied=0)
    U = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
    add_uninstall(HKLM, U, winreg.KEY_WOW64_64KEY, "HKLM")
    add_uninstall(HKLM, U, winreg.KEY_WOW64_32KEY, "HKLM (32-bit)")
    for sid, _ in USERS:
        if sid: add_uninstall(HKU, sid + "\\" + U, 0, "HKU")
    for sid, h in USERS: add_store(sid, h)
    install_roots()
    build_ids()
    print("  %d installed programs found" % len(apps))
    rt = REG["t"] = threading.Thread(target=reg_all, daemon=True)
    windows_installer()
    assign_guid(j(PD, "Package Cache"), r"ProgramData\Package Cache")
    for p in PF:
        nm = os.path.basename(p) if p[0].upper() == WIN[0].upper() else p
        s = j(p, "InstallShield Installation Information")
        if isdir(s): assign_guid(s, nm + r"\InstallShield Installation Information")
        assign("I", p, "install", nm)
        assign("I", j(p, "Common Files"), "install", nm + r"\Common Files")
    assign("P", PD, "data", "ProgramData")
    many = len(USERS) > 1
    for _, h in USERS:
        u = os.path.basename(h) + ": " if many else ""
        L = j(h, r"AppData\Local")
        assign("I", j(L, "Programs"), "install", u + r"AppData\Local\Programs")
        assign("L", L, "data", u + r"AppData\Local")
        assign("R", j(h, r"AppData\Roaming"), "data", u + r"AppData\Roaming")
        assign("W", j(h, r"AppData\LocalLow"), "data", u + r"AppData\LocalLow")
        assign("H", h, "data", u + "Home")
        for t, lab in ((j(L, "Temp"), u + r"AppData\Local\Temp"),):
            if isdir(t): assign("T", t, "temp", lab, keep_orphans=False); orphan(lab, t, "temp")
        if isdir(j(L, "Packages")): orphan(u + r"AppData\Local\Packages", j(L, "Packages"), "data", "sys")
        assign_guid(j(L, "Package Cache"), u + r"AppData\Local\Package Cache")
    t = j(WIN, "Temp")
    if isdir(t): assign("T", t, "temp", r"Windows\Temp", keep_orphans=False); orphan(r"Windows\Temp", t, "temp")
    here = os.path.dirname(sys.executable)      # do not count this tool's own unpacked files
    if os.path.basename(here).startswith("Progotify-"): owned[here.lower()] = -1
    owned[KEPT.lower()] = -1
    if os.environ.get("PROGOTIFY_VIEW"): owned[os.environ["PROGOTIFY_VIEW"].lower()] = -1
    rt.start()
    scan_all()
    rt.join(6)
    return build()

def refresh_run():
    """The refresh button: measure everything again. If that fails, the earlier result stays as it was."""
    t = time.perf_counter()
    while USING[0]: time.sleep(.05)             # a request that still reads the old lists finishes first
    all_ = (apps, by_name, owned, roots, idmap, pub2, long_ids, aliases, extra, trees, bigs, greens, stats, OPEN, META)
    old = [x.copy() for x in all_]
    try:
        res = measure(); META["secs"] = round(time.perf_counter() - t, 1)
        CLEAN["data"] = pack_data(res); save(page(res)); CLEAN["state"] = "done"
    except Exception as e:
        for x, o in zip(all_, old):
            x.clear(); (x.extend if isinstance(x, list) else x.update)(o)
        CLEAN.update(state="error", msg=str(e)[:200])

def main():
    try: sys.stdout.reconfigure(errors="replace")
    except Exception: pass
    args = sys.argv[1:]
    adm = is_admin()
    if not adm and not {"--elevated", "--no-admin"} & set(args):
        print("\n  Asking for administrator permission...")
        if elevate(): return
        print("  Permission not given. Continuing without it; some folders will stay hidden.")
    print("\n  PROGOTIFY STORAGE CHOR FINDER - finds which program really eats your disk")
    print("  (scanning only looks; nothing is deleted unless you choose it in the report)")
    print("  By progotify.com - free for everyone, not for sale\n")
    enable_backup_privilege()
    url = None
    if "--tray" in args:                                        # clicked in the tray: the widget opens at once and shows how far the scan is
        CLEAN["state"] = "scan"; url = serve(""); tell_address(url); release_console()
        def quit_early():
            while CLEAN["state"] == "scan":
                if window_gone(): os._exit(0)                   # closed during the scan, which only looks
                time.sleep(.3)
        threading.Thread(target=quit_early, daemon=True).start()
    try: res = measure()
    except Exception:
        CLEAN["state"] = "error"
        while url and not window_gone(): time.sleep(.5)
        raise
    secs = time.perf_counter() - T0
    META.update(secs=round(secs, 1), admin=adm, pc=env.get("COMPUTERNAME", ""))
    html = page(res)
    out = save(html)
    if url: CLEAN.update(data=pack_data(res), state="idle")
    print("  Done in %.1f seconds\n" % secs)
    print("  %-40s %10s   %s" % ("PROGRAM", "REAL SIZE", "WINDOWS SAYS"))
    print("  " + "-" * 66)
    for a in [a for a in res if a["t"] == "app"][:15]:
        print("  %-40s %10s   %s" % (a["n"][:40], human(a["s"]), human(a["r"]) if a["r"] else "-"))
    if out: print("\n  Report saved: " + out)
    if "--no-open" in args and "--serve" not in args: return
    first = url is None; url = url or serve(html)
    if url and "--serve" in args: print("  URL " + url, flush=True)
    if not first: pass
    elif os.environ.get("PROGOTIFY_EVENT"):                     # started by the .exe: it shows the page in its own window
        tell_address(url)
        if not url and out and "--no-open" not in args: subprocess.Popen([j(WIN, "explorer.exe"), out])
    elif "--no-open" not in args: subprocess.Popen([j(WIN, "explorer.exe"), url or out])   # explorer opens the browser without admin rights
    if not url: return
    if first: release_console()
    try:
        if login_state()["on"]: keep()                       # a newer download also renews the copy that waits in the tray
    except Exception: pass
    # a small silent helper stays only while the report is open in the browser, for the "open folder" buttons
    t = time.monotonic()
    while not PAGE["seen"].wait(.5) and time.monotonic() - t < 90 and not window_gone(): pass
    while PAGE["open"] or CLEAN["state"] in ("run", "rescan") or time.monotonic() - PAGE["left"] < (3 if os.environ.get("PROGOTIFY_EVENT") and "--no-open" not in args else 12): time.sleep(.5)
    for p in list(PROCS):                       # closed in the middle of a refresh
        try: p.kill()
        except OSError: pass

PAGE = {"open": 0, "left": time.monotonic(), "seen": threading.Event()}
def window_gone():
    """The .exe takes its signal back when its window is closed, perhaps before the page was even loaded."""
    h = os.environ.get("PROGOTIFY_EVENT")
    if not h: return False
    k = ctypes.WinDLL("kernel32"); k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    return k.WaitForSingleObject(int(h), 0) == 0x102
def tell_address(url):
    with open(j(os.path.dirname(sys.executable), "address.txt"), "w") as f: f.write(url or "")
def release_console():
    """Tell the launcher to close the black window and let go of it here too."""
    h = os.environ.get("PROGOTIFY_EVENT")
    if not h: return
    k = ctypes.WinDLL("kernel32"); k.SetEvent.argtypes = [ctypes.c_void_p]
    if sys.stdout: sys.stdout.flush()                   # None when there is no usable console
    sys.stdout = sys.stderr = open(os.devnull, "w")
    k.SetEvent(int(h)); k.FreeConsole()

def serve(html):
    """Tiny page server for this PC only, so the report's buttons can open folders in Explorer.
    It can do nothing else: only folders listed in the report, only with the secret address."""
    try:
        import socket
        s = socket.socket(); s.bind(("127.0.0.1", 0)); s.listen(16)
    except Exception: return None
    host = "127.0.0.1:%d" % s.getsockname()[1]; key = "/" + os.urandom(16).hex() + "/"
    body = [html.encode("utf-8")]
    lock = threading.Lock()
    def dress(p): return p.replace("/*FONTS*/", "".join(re.findall(r"@font-face\{.*?\}", HTML))).replace("/*WIN*/0", "1").encode("utf-8")
    def page_now():
        if not html and not CLEAN.get("data"): return dress(LOADING)
        return HTML.replace("/*DATA*/null", CLEAN["data"]).encode("utf-8") if CLEAN.get("data") else body[0]
    def one(c):
        try:
            c.settimeout(5); b = b""
            while b"\r\n\r\n" not in b and len(b) < 16384:
                d = c.recv(4096)
                if not d: return
                b += d
            ls = b.split(b"\r\n\r\n")[0].decode("latin-1").split("\r\n")
            verb, path = ls[0].split(" ")[:2]
            hd = {k.strip().lower(): v.strip() for k, _, v in (l.partition(":") for l in ls[1:])}
            code, out = "404 Not Found", b""
            if hd.get("host") == host and path.startswith(key):
                rest = path[len(key):]; what = rest.partition("/")[0]
                mine = verb == "POST" and hd.get("origin") == "http://" + host
                same = hd.get("x-scan") == str(META.get("gen"))        # numbers from an older scan mean something else now
                if verb == "GET" and not rest: code, out = "200 OK", page_now()
                elif verb == "GET" and rest == "widget":
                    code, out = "200 OK", dress(WIDGET)
                elif verb == "GET" and rest == "login": code, out = "200 OK", json.dumps(login_state()).encode()
                elif verb == "GET" and rest == "disk": code, out = "200 OK", json.dumps(disk()).encode()
                elif mine and rest == "login/later": code, out = "200 OK", json.dumps(login_state(later=True)).encode()
                elif mine and rest in ("login/on", "login/off"): code, out = "200 OK", json.dumps(login_state(rest == "login/on")).encode()
                elif verb == "GET" and rest == "live":          # stays connected while the page is open
                    c.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nCache-Control: no-store\r\n\r\nretry: 2000\n\n")
                    with lock: PAGE["open"] += 1
                    PAGE["seen"].set(); c.settimeout(None)
                    try:
                        while c.recv(1024): pass
                    finally:
                        with lock: PAGE["open"] -= 1; PAGE["left"] = time.monotonic()
                    return
                elif verb == "GET" and rest in ("plan", "running") or mine and re.fullmatch(r"(close|kill)/\d{1,6}", rest):
                    with _clean:
                        ok = CLEAN["state"] not in ("scan", "refresh") and (verb == "GET" or same)
                        if ok: USING[0] += 1
                    if not ok: code = "409 Conflict"
                    else:
                        try:
                            if verb == "GET": r = plan() if rest == "plan" else open_now()
                            else: n = int(rest[len(what) + 1:]); r = {"closed": n < len(apps) and close_app(n, what == "kill")}
                        finally:
                            with _clean: USING[0] -= 1
                        code, out = "200 OK", json.dumps(r).encode()
                elif verb == "GET" and rest == "progress": code, out = "200 OK", json.dumps(progress()).encode()
                elif verb == "GET" and rest == "data": code, out = "200 OK", (CLEAN.get("data") or "null").encode()
                elif mine and (rest == "refresh" or re.fullmatch(r"clean/\d{1,6}(,\d{1,6}){0,2000}", rest)):
                    with _clean:
                        busy = CLEAN["state"] in BUSY or what == "clean" and not same
                        if not busy:
                            d = CLEAN.get("data"); CLEAN.clear(); CLEAN.update(state="refresh" if what == "refresh" else "run", data=d)
                            stats["files"] = 0
                    if busy: code = "409 Conflict"
                    else:
                        code = "204 No Content"
                        if what == "refresh": threading.Thread(target=refresh_run, daemon=True).start()
                        else: threading.Thread(target=clean_run, args=({int(x) for x in rest[6:].split(",")},)).start()
                elif verb == "GET" and rest == "dev":
                    if DEV["l"] is None or CLEAN["state"] in ("scan", "run", "dev"): code = "409 Conflict"
                    else: code, out = "200 OK", json.dumps(dev_list()).encode()
                elif mine and rest == "dev":
                    with _clean:
                        busy = CLEAN["state"] in BUSY
                        if not busy: d = CLEAN.get("data"); CLEAN.clear(); CLEAN.update(state="dev", data=d); stats["files"] = 0
                    if busy: code = "409 Conflict"
                    else: code = "204 No Content"; threading.Thread(target=dev_find, daemon=True).start()
                elif mine and re.fullmatch(r"dev(clean/\d{1,9}/\d{1,6}(,\d{1,6}){0,2000}|open/\d{1,9}/\d{1,6})", rest):    # <number of the search>/<which ones>
                    _, g, w = rest.split("/"); w = sorted({int(x) for x in w.split(",")}); act = what == "devclean"
                    with _clean:
                        l = DEV["l"]; busy = l is None or int(g) != DEV["gen"] or CLEAN["state"] in BUSY; known = not busy and w[-1] < len(l)
                        if known and act: d = CLEAN.get("data"); CLEAN.clear(); CLEAN.update(state="run", data=d)
                    if busy: code = "409 Conflict"
                    elif known and act: code = "204 No Content"; threading.Thread(target=dev_clean, args=(w,)).start()
                    elif known:
                        p = l[w[0]]["p"]; code = "204 No Content" if isdir(p) else "410 Gone"
                        if isdir(p): subprocess.Popen('"%s" /select,"%s"' % (j(WIN, "explorer.exe"), p))
                elif mine and re.fullmatch(r"open/\d{1,7}", rest) and not same: code = "409 Conflict"
                elif mine and re.fullmatch(r"open/\d{1,7}", rest) and int(rest[5:]) < len(OPEN):
                    p, f = OPEN[int(rest[5:])]
                    if f and os.path.isfile(p): cmd = '"%s" /select,"%s"' % (j(WIN, "explorer.exe"), p)
                    elif isdir(p): cmd = '"%s" "%s"' % (j(WIN, "explorer.exe"), p)
                    else: cmd = ""
                    if cmd: subprocess.Popen(cmd); code = "204 No Content"
                    else: code = "410 Gone"
            c.sendall(("HTTP/1.1 %s\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: %d\r\nCache-Control: no-store\r\n"
                       "Referrer-Policy: no-referrer\r\nX-Frame-Options: DENY\r\nConnection: close\r\n\r\n" % (code, len(out))).encode() + out)
        except Exception: pass
        finally: c.close()
    def loop():
        while True:
            try: c, _ = s.accept()
            except OSError: return
            threading.Thread(target=one, args=(c,), daemon=True).start()
    threading.Thread(target=loop, daemon=True).start()
    return "http://" + host + key

try:
    main()
except KeyboardInterrupt:
    pass
except Exception:
    import traceback
    print(); traceback.print_exc()
    if os.environ.get("PROGOTIFY_ERRORS"):                      # only the tests set this
        with open(os.environ["PROGOTIFY_ERRORS"], "a", encoding="utf-8") as f: traceback.print_exc(file=f)
    if "--tray" not in sys.argv: input("\n  Something went wrong. Please send a screenshot of this window. Press Enter to close ")
