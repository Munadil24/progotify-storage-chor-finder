"""Checks the delete rules against real files. Windows only. Works only inside its own test folders.

    python tests/test_safety.py
"""
import _winapi, os, pathlib, shutil, subprocess, sys, tempfile, time, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import build

src = build.script()
T = {"__name__": "tool"}
sys.argv = ["test"]
exec(compile(src[:src.rindex("try:\n    main()")], "tool", "exec"), T)

LOCAL = os.environ["LOCALAPPDATA"]; HOME = os.environ["USERPROFILE"]
BASE = os.path.join(LOCAL, "ProgotifySelfTest"); OLD = time.time() - 9 * 86400


def put(path, size=5000, old=True):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f: f.write(b"x" * size)
    if old: os.utime(path, (OLD, OLD))
    return path


def sweep(path, temp=False, dry=False):
    st = [0, 0, 0]; T["sweep"]("\\\\?\\" + os.path.realpath(path), temp, dry, st)
    return st


class Safety(unittest.TestCase):
    def setUp(self): shutil.rmtree(BASE, ignore_errors=True); os.makedirs(BASE)
    def tearDown(self): shutil.rmtree(BASE, ignore_errors=True)

    def test_allow_list(self):
        ok = [(LOCAL + r"\Temp", "temp"), (LOCAL + r"\App\Cache", "cache"), (LOCAL + r"\App\User Data\Default\Code Cache", "cache"),
              (r"C:\ProgramData\App\cache", "cache"), (HOME + r"\.gradle\caches", "cache")]
        no = [(r"C:\Windows", "temp"), (r"C:\Windows\System32\cache", "cache"), (LOCAL, "cache"), (LOCAL + r"\App\Cache\..\..", "cache"),
              (HOME + r"\Documents\Cache", "cache"), (HOME + r"\Desktop\temp", "cache"), (r"C:\Program Files\App\cache", "cache"),
              (HOME + r"\.ssh\cache", "cache"), (r"C:\ProgramData\Db\log", "cache"), (LOCAL + r"\Temp\..\Google", "temp"),
              (LOCAL + r"\App\User Data", "cache"), (LOCAL + r"\App\Cache", "data")]
        for p, c in ok: self.assertTrue(T["allowed"](p, c), p)
        for p, c in no: self.assertFalse(T["allowed"](p, c), p)

    def test_deletes_files_keeps_folder(self):
        put(BASE + r"\Cache\a"); put(BASE + r"\Cache\s\b"); ro = put(BASE + r"\Cache\ro"); os.chmod(ro, 0o444)
        self.assertEqual(sweep(BASE + r"\Cache"), [3 * 8192, 3, 0])
        self.assertEqual(os.listdir(BASE + r"\Cache"), [])

    def test_dry_run_deletes_nothing(self):
        put(BASE + r"\Cache\a")
        self.assertEqual(sweep(BASE + r"\Cache", dry=True)[1], 1)
        self.assertTrue(os.path.exists(BASE + r"\Cache\a"))

    def test_never_follows_links(self):
        photo = put(BASE + r"\Precious\wedding.jpg"); put(BASE + r"\Cache\a")
        _winapi.CreateJunction(BASE + r"\Precious", BASE + r"\Cache\link")
        sweep(BASE + r"\Cache")
        self.assertTrue(os.path.exists(photo)); self.assertFalse(os.path.exists(BASE + r"\Cache\a"))

    def test_refuses_a_cache_that_is_itself_a_link(self):
        photo = put(BASE + r"\Precious\wedding.jpg")
        os.makedirs(BASE + r"\App"); _winapi.CreateJunction(BASE + r"\Precious", BASE + r"\App\Cache")
        st = [0, 0, 0]; T["sweep"]("\\\\?\\" + BASE + r"\App\Cache", False, False, st)
        self.assertEqual(st, [0, 0, 1]); self.assertTrue(os.path.exists(photo))

    def test_keeps_fresh_temp_files(self):
        put(BASE + r"\T\old"); new = put(BASE + r"\T\new", old=False)
        T["DAY"] = 86400
        sweep(BASE + r"\T", temp=True)
        self.assertTrue(os.path.exists(new))

    def test_skips_files_in_use(self):
        p = put(BASE + r"\Cache\busy"); put(BASE + r"\Cache\free")
        with open(p, "rb"):
            st = sweep(BASE + r"\Cache")
        self.assertTrue(os.path.exists(p)); self.assertEqual(st[1:], [1, 1])

    def test_long_paths(self):
        d = "\\\\?\\" + BASE + r"\Cache" + r"\a_rather_long_folder_name_for_this_test" * 8
        os.makedirs(d)
        with open(d + r"\deep", "wb") as f: f.write(b"x")
        self.assertEqual(sweep(BASE + r"\Cache"), [4096, 1, 0])


DEV = os.path.join(HOME, "ProgotifyDevTest")
class Developer(unittest.TestCase):
    """Only what a project can make again, never what somebody wrote."""
    def setUp(self): self.tearDown(); os.makedirs(DEV)
    def tearDown(self):
        if os.path.exists(DEV): subprocess.run(["cmd", "/c", "rmdir", "/s", "/q", DEV], check=True)
    def is_(self, p, k): self.assertEqual(T["junk"](DEV + "\\" + p), k, p)
    def text(self, p, s): put(DEV + "\\" + p); pathlib.Path(DEV, p).write_text(s)
    def git(self, *a): subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.autocrlf=false", *a], cwd=DEV + r"\web", check=True, capture_output=True)

    def test_rules(self):
        for f in (r"web\package.json", r"web\src\a", r"web\node_modules\b\package.json", r"web\node_modules\b\node_modules\c", r"web\.next\x", r"web\build\mine", r"web\dist\x", r"loose\node_modules\x", r"loose\target\x",
                  r"rs\Cargo.toml", r"rs\target\x", r"py\setup.py", r"py\venv\pyvenv.cfg", r"py\env\x", r"net\obj\project.assets.json", r"net\bin\data.db", r".ext\package.json", r".ext\node_modules\x"): put(DEV + "\\" + f)
        for p, k in ((r"web\node_modules", "pkg"), (r"web\.next", "build"), (r"web\src", None), ("web", None), (r"web\build", None), (r"web\dist", None), (r"web\node_modules\b\node_modules", None), (r"loose\node_modules", None),
                     (r"loose\target", None), (r"rs\target", None), (r"py\venv", "venv"), (r"py\env", None), (r"net\obj", "build"), (r"net\bin", None), (r".ext\node_modules", None), (r"rs\..\web\node_modules", None)): self.is_(p, k)
        self.text(r"web\.gitignore", "/dist/\n#build\n"); self.is_(r"web\dist", "build"); self.is_(r"web\build", None)
        self.text(r"web\.gitignore", "dist\n!dist/keep\n"); self.is_(r"web\dist", None)
        put(DEV + r"\rs\target\CACHEDIR.TAG"); self.is_(r"rs\target", "build")
        put(LOCAL + r"\ProgotifySelfTest\package.json"); put(LOCAL + r"\ProgotifySelfTest\node_modules\x"); self.assertIsNone(T["junk"](LOCAL + r"\ProgotifySelfTest\node_modules")); shutil.rmtree(BASE)
        T["owned"][(DEV + r"\web\.next\app").lower()] = 0
        try: self.is_(r"web\.next", None)                          # an installed program lives in it
        finally: T["owned"].clear()

    def test_git(self):
        for f in (r"web\package.json", r"web\node_modules\x", r"web\sub\package.json", r"web\sub\node_modules\x"): put(DEV + "\\" + f)
        self.git("init"); self.is_(r"web\node_modules", "pkg"); self.git("add", "package.json", "node_modules")
        self.is_(r"web\node_modules", None); self.is_(r"web\sub\node_modules", "pkg")
        self.git("update-index", "--index-version", "4"); self.is_(r"web\sub\node_modules", None)      # cannot be read for certain
        self.git("update-index", "--index-version", "2"); self.git("commit", "-m", "x"); self.git("worktree", "add", r"..\tree")
        put(DEV + r"\tree\sub\package.json"); put(DEV + r"\tree\sub\node_modules\x"); self.is_(r"tree\node_modules", None); self.is_(r"tree\sub\node_modules", "pkg")

    def test_removes_links_but_not_what_they_point_to(self):
        photo = put(DEV + r"\Precious\wedding.jpg"); put(DEV + r"\web\package.json"); ro = put(DEV + r"\web\node_modules\a\b"); os.chmod(ro, 0o444)
        _winapi.CreateJunction(DEV + r"\Precious", DEV + r"\web\node_modules\link")
        st = [0, 0, 0]; T["discard"](DEV + r"\web\node_modules", True, st); self.assertEqual(st, [8192, 1, 0]); self.assertTrue(os.path.exists(ro))
        st = [0, 0, 0]; T["discard"](DEV + r"\web\node_modules", False, st); self.assertEqual(st, [8192, 1, 0])
        self.assertFalse(os.path.lexists(DEV + r"\web\node_modules")); self.assertTrue(os.path.exists(photo) and os.path.exists(DEV + r"\web\package.json"))
        os.makedirs(DEV + r"\two"); put(DEV + r"\two\package.json"); _winapi.CreateJunction(DEV + r"\Precious", DEV + r"\two\node_modules"); self.is_(r"two\node_modules", None)

    def test_shared_files_free_nothing(self):
        put(DEV + r"\store"); put(DEV + r"\web\package.json"); put(DEV + r"\web\node_modules\.pnpm\own"); os.link(DEV + r"\store", DEV + r"\web\node_modules\.pnpm\same")
        st = [0, 0, 0]; T["discard"](DEV + r"\web\node_modules", False, st); self.assertEqual(st, [8192, 2, 0]); self.assertTrue(os.path.exists(DEV + r"\store"))

    def test_program_at_work(self):
        put(DEV + r"\web\package.json"); put(DEV + r"\web\node_modules\x"); os.makedirs(DEV + r"\web\src")
        q = subprocess.Popen(["ping", "-n", "60", "127.0.0.1"], cwd=DEV + r"\web\src", stdout=subprocess.DEVNULL)
        try:
            time.sleep(1); self.assertEqual(T["cwd_of"](q.pid).lower(), (DEV + r"\web\src").lower())
            l = [(r"C:\Windows\System32\PING.EXE", T["cwd_of"](q.pid))]
            self.assertEqual(T["busy_in"](l, DEV + r"\web\node_modules"), ["PING.EXE"]); self.assertEqual(T["busy_in"](l, DEV + r"\other\node_modules"), [])
            self.assertEqual(T["busy_in"]([(r"C:\Windows\System32\cmd.exe", DEV + r"\web")], DEV + r"\web\node_modules"), [])
        finally: q.kill(); q.wait()


if __name__ == "__main__": unittest.main(verbosity=2)
