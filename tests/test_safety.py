"""Checks the delete rules against real files. Windows only. Works only inside its own test folders.

    python tests/test_safety.py
"""
import _winapi, os, pathlib, shutil, sys, tempfile, time, unittest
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


if __name__ == "__main__": unittest.main(verbosity=2)
