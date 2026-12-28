"""Runs the finished .exe from start to end on a made-up app, through the same local page the report uses. Windows only.

    python tests/test_exe.py dist/Progotify-Storage-Chor-Finder.exe
"""
import json, os, re, shutil, subprocess, sys, time, urllib.error, urllib.request
exe = os.path.abspath(sys.argv[1]); base = os.path.join(os.environ["LOCALAPPDATA"], "ProgotifyDemoApp")
shutil.rmtree(base, ignore_errors=True)
os.makedirs(base + r"\Cache\deep"); os.makedirs(base + r"\Settings")
for p, n in ((r"\Cache\deep\big", 40), (r"\Cache\small", 2), (r"\Settings\login", 1)):
    with open(base + p, "wb") as f: f.write(os.urandom(n << 20))

t0 = time.time()
p = subprocess.Popen([exe, "--no-open", "--no-admin", "--serve"], stdout=subprocess.PIPE, stdin=subprocess.DEVNULL)
url = None
for line in p.stdout:
    s = line.decode("utf-8", "replace").rstrip(); print(s.split("\r")[-1])
    m = re.search(r"URL (http://127\.0\.0\.1:\d+/\w+/)", s)
    if m: url = m.group(1); break
assert url, "the tool did not start its page"
print("ready after %.1f s" % (time.time() - t0))
origin = url.rsplit("/", 2)[0]

def call(path="", post=False, headers=None, base_url=None):
    r = urllib.request.Request((base_url or url) + path, method="POST" if post else "GET", headers=headers or ({"Origin": origin} if post else {}))
    try:
        with urllib.request.urlopen(r, timeout=120) as f: return f.status, f.read()
    except urllib.error.HTTPError as e: return e.code, b""

html = call()[1].decode("utf-8"); data = json.loads(re.search(r"let D=(.*);\n", html).group(1))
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
new = json.loads(call("data")[1]); left = next(a for a in new["apps"] if a["u"] == app["u"])
assert left["s"] == 1 << 20, left
print("cleaned 42 MB, settings untouched")
shutil.rmtree(base)
p.kill()
print("OK")
