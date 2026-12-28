"""Runs the finished .exe from start to end on a made-up app, through the same local page the report uses. Windows only.

    python tests/test_exe.py dist/Progotify-Storage-Chor-Finder.exe
"""
import json, os, re, shutil, subprocess, sys, time, urllib.error, urllib.request, winreg
exe = os.path.abspath(sys.argv[1]); base = os.path.join(os.environ["LOCALAPPDATA"], "ProgotifyDemoApp")
shutil.rmtree(base, ignore_errors=True)
os.makedirs(base + r"\Cache\deep"); os.makedirs(base + r"\Settings")
for p, n in ((r"\Cache\deep\big", 40), (r"\Cache\small", 2), (r"\Settings\login", 1)):
    with open(base + p, "wb") as f: f.write(os.urandom(n << 20))

# a second app that Windows lists as installed, removed later by hand
gone = os.path.join(os.environ["LOCALAPPDATA"], "Programs", "Zorbit Demo Player"); KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\ZorbitDemoPlayer"
os.makedirs(gone, exist_ok=True)
with open(gone + r"\player.dat", "wb") as f: f.write(os.urandom(5 << 20))
with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as k:
    for n, v in (("DisplayName", "Zorbit Demo Player"), ("InstallLocation", gone), ("UninstallString", gone + r"\remove.exe")): winreg.SetValueEx(k, n, 0, winreg.REG_SZ, v)

t0 = time.time()
p = subprocess.Popen([exe, "--no-open", "--no-admin", "--serve"], stdout=subprocess.PIPE, stdin=subprocess.DEVNULL)
url = gen = None
for line in p.stdout:
    s = line.decode("utf-8", "replace").rstrip(); print(s.split("\r")[-1])
    m = re.search(r"URL (http://127\.0\.0\.1:\d+/\w+/)", s)
    if m: url = m.group(1); break
assert url, "the tool did not start its page"
print("ready after %.1f s" % (time.time() - t0))
origin = url.rsplit("/", 2)[0]

def call(path="", post=False, headers=None, base_url=None):
    r = urllib.request.Request((base_url or url) + path, method="POST" if post else "GET", headers=headers or ({"Origin": origin, "X-Scan": str(gen)} if post else {}))
    try:
        with urllib.request.urlopen(r, timeout=120) as f: return f.status, f.read()
    except urllib.error.HTTPError as e: return e.code, b""

html = call()[1].decode("utf-8"); data = json.loads(re.search(r"let D=(.*);\n", html).group(1)); gen = data["gen"]
print("programs found:", sum(a["t"] == "app" for a in data["apps"]), "| scanned:", data["files"], "in", data["secs"], "s | denied:", data["denied"])
assert "Progotify" in html and data["files"] > 0
assert call("", base_url=origin + "/")[0] == 404                                    # no secret, no page
assert call("clean/0", post=True, headers={"Origin": "http://evil.example"})[0] == 404   # other sites cannot press the button
assert call("clean/0", post=True, headers={"X": "1"})[0] == 404

app = next(a for a in data["apps"] if a["n"].endswith("ProgotifyDemoApp"))
item = next(i for i in json.loads(call("plan")[1])["items"] if i["u"] == app["u"])
assert item["z"] == 42 << 20 and not item["run"], item
assert call("clean/%d" % app["u"], post=True)[0] == 204
for _ in range(300):
    r = json.loads(call("progress")[1])
    if r["state"] in ("done", "error"): break
    time.sleep(.2)
assert r["state"] == "done" and r["z"] == 42 << 20, r
assert os.path.isdir(base + r"\Cache") and not os.listdir(base + r"\Cache")
assert os.path.getsize(base + r"\Settings\login") == 1 << 20
new = json.loads(call("data")[1]); assert new["gen"] > gen; assert call("clean/%d" % app["u"], post=True)[0] == 409; gen = new["gen"]   # old numbers are refused
assert any(a["n"] == "Zorbit Demo Player" and a["t"] == "app" and a["s"] >= 5 << 20 for a in new["apps"])
left = next(a for a in new["apps"] if a["u"] == app["u"])
assert left["s"] == 1 << 20, left
print("cleaned 42 MB, settings untouched")

# refresh: files deleted and programs removed by hand are noticed, but only when asked
os.remove(base + r"\Settings\login")
with open(base + r"\Settings\new", "wb") as f: f.write(os.urandom(7 << 20))
shutil.rmtree(gone); winreg.DeleteKey(winreg.HKEY_CURRENT_USER, KEY); time.sleep(2)
assert json.loads(call("data")[1])["gen"] == gen, "scanned again without being asked"
assert call("refresh", post=True, headers={"Origin": "http://evil.example"})[0] == 404 and call("refresh")[0] == 404
t0 = time.time(); assert call("refresh", post=True)[0] == 204
assert call("refresh", post=True)[0] == 409 and call("plan")[0] == 409 and call("clean/%d" % app["u"], post=True)[0] == 409   # one thing at a time
assert call()[0] == 200                                                             # the old view stays usable meanwhile
seen = set()
for _ in range(3000):
    r = json.loads(call("progress")[1]); seen.add(r["files"])
    if r["state"] in ("done", "error"): break
    time.sleep(.2)
assert r["state"] == "done", r
new = json.loads(call("data")[1]); assert new["gen"] > gen; gen = new["gen"]
app = next(a for a in new["apps"] if a["n"].endswith("ProgotifyDemoApp")); assert app["s"] == 7 << 20, app
assert not any("Zorbit" in a["n"] for a in new["apps"]), "a removed program is still listed"
assert len({(a["n"], a["t"]) for a in new["apps"]}) >= len(new["apps"]) - 3 and abs(len(new["apps"]) - len(data["apps"])) < 10
assert '"gen":%d' % gen in call()[1].decode("utf-8")                                # reloading the page shows the new result
print("refreshed in %.1f s, %d progress steps: new sizes, removed program gone" % (time.time() - t0, len(seen)))

# an app that is open: found by its folder, closed only when asked
demo = base + r"\demo.exe"; shutil.copy(os.path.join(os.environ["SystemRoot"], "System32", "ping.exe"), demo)
put = os.path.join(base, "Cache", "again")
with open(put, "wb") as f: f.write(b"x" * (3 << 20))
q = subprocess.Popen([demo, "-n", "900", "127.0.0.1"], stdout=subprocess.DEVNULL, creationflags=0x08000000); time.sleep(1); assert q.poll() is None
u = str(app["u"]); r = json.loads(call("running")[1])
assert r[u]["exe"] == ["demo.exe"] and not r[u]["win"], r
assert call("clean/" + u, post=True)[0] == 204
for _ in range(600):
    r = json.loads(call("progress")[1])
    if r["state"] in ("done", "error"): break
    time.sleep(.2)
assert r["items"][0]["run"] and os.path.exists(put), "cleaned an app that was open"
gen = json.loads(call("data")[1])["gen"]
assert call("kill/" + u, post=True, headers={"Origin": "http://evil.example"})[0] == 404 and q.poll() is None
assert json.loads(call("close/" + u, post=True)[1])["closed"] is False and q.poll() is None      # no window to close politely
assert json.loads(call("kill/" + u, post=True)[1])["closed"] is True and q.wait(5) is not None
assert u not in json.loads(call("running")[1])
print("open app: noticed, left alone, then closed on request")
shutil.rmtree(base)
p.kill(); time.sleep(100)                                     # the helper of this run stops by itself when no page is open
args = [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_window.py"), exe]
if os.environ.get("GITHUB_ACTIONS"):
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pillow"], check=True); args.append(os.path.join(os.environ["RUNNER_TEMP"], "window.png"))
sys.stdout.flush(); subprocess.run(args, check=True)
print("OK")
