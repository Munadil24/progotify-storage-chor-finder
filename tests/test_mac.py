"""Runs the finished Mac app from start to end on a made-up app, then opens its window. macOS only.

    python3 tests/test_mac.py dist/Progotify-Storage-Chor-Finder-Mac.dmg [picture.png]
"""
import base64, json, os, plistlib, re, shutil, signal, subprocess, sys, threading, time
H = os.path.expanduser("~"); L = H + "/Library"; ID = "com.progotify-selftest.zorbit"; APP = H + "/Applications/Zorbit Demo Player.app"
run = lambda *a, **k: subprocess.run(a, check=True, **k)
dmg = os.path.abspath(sys.argv[1]); print("dmg: %.2f MB" % (os.path.getsize(dmg) / 1e6)); assert os.path.getsize(dmg) < 5_000_000
vol = "/tmp/chor-disk"; home = "/tmp/chor-app"; shutil.rmtree(home, ignore_errors=True); os.makedirs(home)
run("hdiutil", "attach", dmg, "-nobrowse", "-readonly", "-mountpoint", vol, stdout=subprocess.DEVNULL)
print(sorted(os.listdir(vol))); assert os.readlink(vol + "/Applications") == "/Applications"
run("ditto", vol + "/Progotify Storage Chor Finder.app", home + "/Progotify Storage Chor Finder.app"); run("hdiutil", "detach", vol, stdout=subprocess.DEVNULL)
tool = home + "/Progotify Storage Chor Finder.app"; exe = tool + "/Contents/MacOS/StorageChorFinder"
run("codesign", "--verify", "--strict", "--verbose=2", tool); arch = subprocess.run(["lipo", "-archs", exe], capture_output=True, text=True).stdout.split(); print("runs on:", arch, "| this Mac:", os.uname().machine, subprocess.run(["sw_vers", "-productVersion"], capture_output=True, text=True).stdout.strip())
assert set(arch) == {"arm64", "x86_64"}

# an app with a window, its data and its caches
def put(p, mb):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f: f.write(os.urandom(mb << 20))
DATA = [L + "/Application Support/Zorbit Demo Player", L + "/Caches/" + ID, L + "/Containers/" + ID, L + "/Logs/Zorbit Demo Player", L + "/Application Support/Progotify Gone App"]
def tidy():
    for d in DATA + [APP]: shutil.rmtree(d, ignore_errors=True)
tidy(); os.makedirs(APP + "/Contents/MacOS")
with open(home + "/z.m", "w") as f: f.write('#import <Cocoa/Cocoa.h>\nint main(){@autoreleasepool{NSApplication*a=NSApplication.sharedApplication;a.activationPolicy=NSApplicationActivationPolicyRegular;NSWindow*w=[[NSWindow alloc]initWithContentRect:NSMakeRect(40,40,200,120) styleMask:NSWindowStyleMaskTitled backing:NSBackingStoreBuffered defer:NO];[w orderFront:nil];[a run];}}\n')
run("clang", "-fobjc-arc", home + "/z.m", "-framework", "Cocoa", "-o", APP + "/Contents/MacOS/zorbit")
with open(APP + "/Contents/Info.plist", "wb") as f: plistlib.dump({"CFBundleIdentifier": ID, "CFBundleExecutable": "zorbit", "CFBundleName": "Zorbit Demo Player", "CFBundlePackageType": "APPL", "CFBundleShortVersionString": "3.2"}, f)
put(DATA[0] + "/login", 5); put(DATA[0] + "/Code Cache/js/a", 7); put(DATA[1] + "/deep/big", 40); put(DATA[2] + "/Data/Documents/saved", 3); put(DATA[2] + "/Data/Library/Caches/c", 4); put(DATA[3] + "/today.log", 2); put(DATA[4] + "/x", 6)
os.symlink(DATA[0], DATA[1] + "/link")

t0 = time.time(); p = subprocess.Popen([exe, "--stdio"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
def stuck():                                                      # tells where it hangs instead of just waiting
    print("no answer after 6 minutes"); print(subprocess.run(["sample", str(p.pid), "2"], capture_output=True, text=True).stdout[:9000]); subprocess.run(["screencapture", "-x", "/tmp/stuck.png"]); p.kill()
timer = threading.Timer(360, stuck); timer.start()
assert p.stdout.readline().strip() == b"ready"; timer.cancel(); print("scanned after %.1f s" % (time.time() - t0)); gen = 0
def ask(verb, path="-", g=None):
    p.stdin.write(("%s %s %s\n" % (verb, path, gen if g is None else g)).encode()); p.stdin.flush()
    code, n = map(int, p.stdout.readline().split()); b = p.stdout.read(n); p.stdout.readline(); return code, b
def js(path): c, b = ask("GET", path); assert c == 200, (path, c); return json.loads(b)
def wait():
    for _ in range(3000):
        r = js("progress")
        if r["state"] in ("done", "error"): break
        time.sleep(.2)
    assert r["state"] == "done", r; return r
def load():
    global gen; d = js("data"); gen = d["gen"]; return d
d = load(); c = {}
for a in d["apps"]: c[a["t"]] = c.get(a["t"], 0) + 1
print("found:", c, "| files:", d["files"], "in", d["secs"], "s | not readable:", d["denied"], "| full access:", d["full"])
for a in sorted(d["apps"], key=lambda a: -a["s"])[:25]: print("  %-34s %-5s %9.1f MB  own %9.1f  cache %8.1f  %s" % (a["n"][:34], a["t"], a["s"] / 1e6, a["r"] / 1e6, a["k"].get("cache", 0) / 1e6, "; ".join(x["n"].replace(H, "~") + ("?" if x.get("g") else "") for x in a["d"][1:4])[:150]))
app = lambda d, n: next((a for a in d["apps"] if a["n"] == n), None)
z = app(d, "Zorbit Demo Player"); M = 1 << 20; near = lambda a, b: abs(a - b) < 200_000
assert z and z["t"] == "app" and z["v"] == "3.2" and near(z["k"]["cache"], 53 * M) and near(z["k"]["data"], 8 * M), z
g = app(d, "Progotify Gone App"); assert g and g["t"] == "left" and near(g["s"], 6 * M), g
assert not any("Progotify Storage" in a["n"] for a in d["apps"])
html = ask("GET")[1].decode(); assert '"gen":%d' % gen in html and "স্টোরেজ চোর" in html and "@@" not in html and "/*FONTS*/" not in html

w = ask("GET", "widget")[1].decode(); assert "clean/" in w and "@@" not in w and "/*FONTS*/" not in w; assert js("progress")["gen"] == gen and "on" in js("login")
k = js("disk"); print("summary:", k); assert 0 < k["free"] < k["size"] and [x["s"] for x in k["top"]] == sorted((a["s"] for a in d["apps"] if a["t"] == "app"), reverse=True)[:3]

# an app that is open is left alone, and closes when asked
q = subprocess.Popen([APP + "/Contents/MacOS/zorbit"]); time.sleep(4); r = js("running").get(str(z["u"])); print("open:", r); assert r and r["exe"] == ["zorbit"] and r["win"], r
assert ask("POST", "clean/%d" % z["u"])[0] == 204; assert wait()["items"][0]["run"] and os.path.exists(DATA[1] + "/deep/big"); d = load(); z = app(d, "Zorbit Demo Player")
assert json.loads(ask("POST", "close/%d" % z["u"])[1])["closed"] is True and q.wait(5) is not None
q = subprocess.Popen([APP + "/Contents/MacOS/zorbit"]); time.sleep(2); assert json.loads(ask("POST", "kill/%d" % z["u"])[1])["closed"] is True and q.wait(5) == -signal.SIGKILL

i = next(i for i in js("plan")["items"] if i["u"] == z["u"]); assert near(i["z"], 53 * M) and not i["run"], i
assert ask("POST", "clean/%d" % z["u"], 999)[0] == 409; assert ask("POST", "clean/%d" % z["u"])[0] == 204; r = wait(); assert near(r["z"], 53 * M) and r["items"][0]["s"] == 0, r
assert os.path.isdir(DATA[1]) and os.listdir(DATA[1]) == ["link"] and not os.listdir(DATA[2] + "/Data/Library/Caches") and os.path.exists(DATA[0] + "/login") and os.path.exists(DATA[2] + "/Data/Documents/saved")
d = load(); assert near(app(d, "Zorbit Demo Player")["k"]["data"], 8 * M) and "cache" not in app(d, "Zorbit Demo Player")["k"]; print("cleaned 53 MB, settings and saved work untouched")
shutil.rmtree(APP); put(DATA[4] + "/y", 5); t0 = time.time(); assert ask("POST", "refresh")[0] == 204; assert ask("POST", "refresh")[0] == 409; wait(); d = load()
z = app(d, "Zorbit Demo Player"); assert (not z or z["t"] == "left") and near(app(d, "Progotify Gone App")["s"], 11 * M); print("refreshed in %.1f s: removed app gone, new size right" % (time.time() - t0))
p.stdin.close(); assert p.wait(20) == 0; tidy()

subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_mac_page.py"), tool], check=True)

# the window
subprocess.run(["defaults", "write", "com.apple.dock", "autohide", "-bool", "true"]); w = subprocess.Popen([exe]); pic = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else "/tmp/window.png"
def look():
    from PIL import Image
    if subprocess.run(["screencapture", "-x", pic]).returncode: return -1
    c = Image.open(pic).convert("RGB").resize((400, 260)); b = c.tobytes(); return sum(1 for i in range(0, len(b), 3) if b[i + 1] > 180 and b[i + 1] > b[i + 2] + 80 and b[i] > 100)
n = 0
for k in range(45):
    time.sleep(2); assert w.poll() is None, "the app closed by itself"; n = look()
    if n > 1200: break
time.sleep(2); n = look(); print("lime pixels", n, "after %d s" % (2 * k + 2))
if os.environ.get("GITHUB_ACTIONS"):
    from PIL import Image
    import io
    b = io.BytesIO(); i = Image.open(pic).convert("RGB"); i.resize((900, 900 * i.height // i.width)).save(b, "JPEG", quality=45); s = base64.b64encode(b.getvalue()).decode()
    for k in range(0, len(s), 1000): print("PIC", s[k:k + 1000])
assert n > 1200, "the report is not visible in the window"
w.terminate(); w.wait(20); print("OK")
