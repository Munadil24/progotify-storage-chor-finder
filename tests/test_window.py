"""Opens the finished .exe the way a person does and checks its own window. Windows with WebView2 only.

    python tests/test_window.py dist/Progotify-Storage-Chor-Finder.exe [picture.png]
"""
import ctypes, glob, os, subprocess, sys, tempfile, time
from ctypes import wintypes as w
exe = os.path.abspath(sys.argv[1]); u = ctypes.WinDLL("user32"); u.FindWindowW.restype = w.HWND; u.FindWindowW.argtypes = [w.LPCWSTR, w.LPCWSTR]
u.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]; u.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
webviews = lambda: subprocess.run(["tasklist", "/fi", "imagename eq msedgewebview2.exe", "/fo", "csv", "/nh"], capture_output=True, text=True).stdout.count("msedgewebview2")
left = lambda: glob.glob(os.path.join(os.environ["SystemRoot"], "Temp", "Progotify-*")) + glob.glob(os.path.join(tempfile.gettempdir(), "Progotify*-*"))
def webview2():
    import winreg
    for r, k in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node"), (winreg.HKEY_CURRENT_USER, "Software")):
        try:
            with winreg.OpenKey(r, k + r"\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}") as q: return winreg.QueryValueEx(q, "pv")[0]
        except OSError: pass
v = webview2(); print("WebView2:", v)
if not v: print("skipped: no WebView2 here"); sys.exit()
before = webviews(); errors = os.environ["PROGOTIFY_ERRORS"] = os.path.join(tempfile.gettempdir(), "window-test-errors.txt")
import winreg
NOTE = r"Software\Progotify\StorageChorFinder"                   # the first time it asks whether the icon may stay
try: winreg.DeleteKey(winreg.HKEY_CURRENT_USER, NOTE)
except FileNotFoundError: pass
p = subprocess.Popen([exe, "--no-admin"], creationflags=subprocess.CREATE_NEW_CONSOLE); t0 = time.time(); h = None
while not h and time.time() - t0 < 900 and p.poll() is None: time.sleep(.5); h = u.FindWindowW("ProgotifyStorageChorFinder", None)
assert h, "the window did not open"
t = ctypes.create_unicode_buffer(200); u.GetWindowTextW(h, t, 200); print("window after %.0f s:" % (time.time() - t0), ascii(t.value))
time.sleep(12)
assert u.IsWindow(h) and p.poll() is None, "the window did not stay open"
assert webviews() > before, "the page is not shown with WebView2"
def picture(h, name, least, most=90):                                   # what the window shows, once enough of it is lime
    if len(sys.argv) < 3: return
    from PIL import ImageGrab
    def look():
        r = w.RECT(); u.GetWindowRect(h, ctypes.byref(r)); im = ImageGrab.grab((r.left, r.top, r.right, r.bottom))
        c = im.convert("RGB").resize((200, 130)); return im, sum(1 for a in c.getdata() if a[1] > 180 and a[1] > a[2] + 80 and a[0] > 100)
    t1 = time.time(); im, lime = look()                     # the first start of WebView2 can be slow on a busy computer
    while lime <= least and time.time() - t1 < most: time.sleep(2); im, lime = look()
    print("%s visible after %.0f s more" % (name, time.time() - t1)); im.save(os.path.splitext(sys.argv[2])[0] + "-" + name + ".png")
    if os.environ.get("GITHUB_ACTIONS"):                    # show the picture in the log
        import base64, io
        b = io.BytesIO(); k = min(700, im.width); im.convert("RGB").resize((k, k * im.height // im.width)).save(b, "JPEG", quality=38); s = base64.b64encode(b.getvalue()).decode()
        for i in range(0, len(s), 1000): print("PIC-" + name, s[i:i + 1000])
    print("picture", im.size, "lime pixels", lime); assert lime > least, "the %s is not visible" % name
def until(f, what, s=30):
    t1 = time.time()
    while not f():
        if time.time() - t1 >= s or p.poll() is not None:
            if os.path.exists(errors): print(open(errors, encoding="utf-8").read())
            raise AssertionError("%s (after %.1f s, exit code %s)" % (what, time.time() - t1, p.poll()))
        time.sleep(.2)
def ended(q):                                                   # tells what is still there instead of just failing
    try: return q.wait(40)
    except subprocess.TimeoutExpired:
        for n in (os.path.basename(exe), "python.exe", "msedgewebview2.exe"): print(subprocess.run(["tasklist", "/v", "/fi", "imagename eq " + n, "/fo", "csv", "/nh"], capture_output=True, text=True, errors="replace").stdout.strip())
        print("window:", u.FindWindowW("ProgotifyStorageChorFinder", None), "left:", left()); sys.stdout.flush(); raise
picture(h, "question", 60)
with winreg.CreateKey(winreg.HKEY_CURRENT_USER, NOTE) as k: winreg.SetValueEx(k, "Asked", 0, winreg.REG_DWORD, 1)

# X leaves it in the tray; a click on the icon opens and closes the widget (messages as Windows sends them)
TRAY, QUIT, CLICK = 0x8001, 0x8003, 0x0202; seen = lambda x: bool(x and u.IsWindowVisible(x)); small = lambda: u.FindWindowW("ProgotifyStorageChorWidget", None)
u.PostMessageW(h, 0x10, 0, 0); until(lambda: not seen(h), "X did not hide the window"); time.sleep(6); assert p.poll() is None, "it did not stay in the tray"
u.PostMessageW(h, TRAY, 1, CLICK); until(lambda: seen(small()), "the widget did not open"); picture(small(), "widget", 300)
assert seen(small()) and not seen(h); u.PostMessageW(h, TRAY, 1, CLICK); until(lambda: not seen(small()), "the widget did not close"); time.sleep(1)
u.PostMessageW(h, TRAY, 1, CLICK); until(lambda: seen(small()), "the widget did not open again")
q = subprocess.Popen([exe, "--no-admin"], creationflags=subprocess.CREATE_NEW_CONSOLE); assert q.wait(20) == 0; until(lambda: seen(h), "a second start did not bring the window back"); print("tray, widget and second start work")
u.PostMessageW(h, QUIT, 0, 0)
ended(p); print("closed; left behind:", [(d, os.listdir(d)) for d in left()]); assert not left()

# started together with Windows: only an icon, no scan, until somebody clicks it; then the widget, not the report
wait = lambda: u.FindWindowW("ProgotifyStorageChorWaiting", None); main = lambda: u.FindWindowW("ProgotifyStorageChorFinder", None)
def tray(): return subprocess.Popen([exe, "--tray"], creationflags=subprocess.CREATE_NEW_CONSOLE)
p = tray(); until(wait, "it does not wait in the tray"); time.sleep(5); assert p.poll() is None and not main() and not left(), "it did more than wait"
q = tray(); assert q.wait(20) == 0 and p.poll() is None                         # one is enough
u.PostMessageW(wait(), TRAY, 1, CLICK); until(lambda: seen(small()), "the click did not open the widget", 120); assert not seen(main()) and not wait(); picture(small(), "scanning", -1)
assert not u.FindWindowW(None, "Progotify Storage Chor Finder"), "a black window is shown"; picture(small(), "waiting", 300, 900)
u.PostMessageW(main(), QUIT, 0, 0); assert ended(p) == 0 and not left()
for i in range(4):                                              # this once failed only now and then
    p = tray(); until(wait, "it does not wait in the tray"); u.PostMessageW(wait(), TRAY, 1, CLICK); t1 = time.time()
    until(lambda: seen(small()), "click %d did not open the widget" % (i + 2), 120); print("widget again after %.1f s" % (time.time() - t1), flush=True)
    u.PostMessageW(main(), QUIT, 0, 0); assert ended(p) == 0 and not left()
p = tray(); until(wait, "it does not wait in the tray"); q, p0 = p, p; p = subprocess.Popen([exe, "--no-admin"], creationflags=subprocess.CREATE_NEW_CONSOLE); assert p0.wait(20) == 0
until(lambda: seen(main()), "started by hand, the window did not open", 900); picture(main(), "report", 60); u.PostMessageW(main(), QUIT, 0, 0); ended(p); assert not left(); print("waiting in the tray works")
print("OK")
