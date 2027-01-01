// Checks the Mac engine's delete rules and matching against real files, in a made-up home folder. Runs on macOS and Linux.
//    c++ -std=c++17 -Isrc/mac tests/test_mac_engine.cpp src/mac/engine.cpp -o /tmp/t && /tmp/t
#include "engine.h"
#include <climits>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <sys/stat.h>
#include <unistd.h>
using std::string;
static int bad = 0, done = 0;
#define CHECK(x) do { done++; if (!(x)) { bad++; printf("FAILED line %d: %s\n", __LINE__, #x); } } while (0)
static string H;
static void put(const string &p, int mb = 0) {                       // 0: a few bytes
    string q = H + "/" + p; for (size_t i = H.size() + 1; (i = q.find('/', i)) != string::npos; i++) mkdir(q.substr(0, i).c_str(), 0755);
    std::ofstream f(q); f << string(mb ? (size_t)mb << 20 : 5000, 'x');
}
static bool has(const string &p) { struct stat s; return !lstat((H + "/" + p).c_str(), &s); }
static bool in(const string &s, const string &x) { return s.find(x) != string::npos; }
static string app(const string &json, const string &name) {          // the part of the report about one app
    size_t i = json.find("\"n\":\"" + name + "\",\"v\""); if (i == string::npos) return "";
    size_t a = json.rfind("{\"u\":", i), b = json.find("{\"u\":", i); return json.substr(a, b == string::npos ? b : b - a);
}
static bool size(const string &a, const string &key, double mb) {     // file systems round differently, so nearly right is right
    size_t i = a.find("\"" + key + "\":"); double v = i == string::npos ? -1 : atof(a.c_str() + i + key.size() + 3) / (1 << 20);
    if (v > mb - .2 && v < mb + .2 + mb * .015) return true;             // APFS sometimes sets aside a little more than a file needs
    printf("  %s is %.3f MB, expected %.3f\n%s\n", key.c_str(), v, mb, a.c_str()); return false;
}
int main() {
    char t[] = "/tmp/chorXXXXXX", r[PATH_MAX]; H = realpath(mkdtemp(t), r);
    std::vector<Proc> open; std::vector<int> stopped; string shown;
    auto a = [&](string n, string id) { put("Applications/" + n + ".app/Contents/MacOS/" + n, 2); return AppInfo{n, id, H + "/Applications/" + n + ".app", "1.0", "", {}, {n}, false}; };
    std::vector<AppInfo> apps{a("Google Chrome", "com.google.Chrome"), a("Visual Studio Code", "com.microsoft.VSCode"), a("Zorbit Player", "com.zorbit.player"), a("Xcode", "com.apple.dt.Xcode"), a("Notes Plus", "org.notesplus.mac")};
    apps[4].groups = {"AB12CD34EF.odd.shared.name"};
    Platform p; p.home = H; p.library = H + "/SysLibrary"; p.appFolders = {H + "/Applications"}; p.brew = {}; p.own = {H + "/Library/Caches/com.progotify.test"};
    p.apps = [&] { return apps; }; p.programs = [&] { return open; }; p.stop = [&](int pid, bool f) { if (f) { stopped.push_back(pid); open.clear(); } }; p.show = [&](const string &x, bool) { shown = x; };
    Engine e(p);

    // what may be emptied
    for (auto x : {"Library/Caches/Google/Chrome", "Library/Caches/com.spotify.client", "Library/Logs/Zoom", "Library/Application Support/Code/Cache", "Library/Application Support/Google/Chrome/Default/Code Cache",
                   "Library/Containers/com.foo.bar/Data/Library/Caches", "Library/Group Containers/AB.foo/Library/Caches", ".npm/_cacache", ".gradle/caches"}) CHECK(e.allowed(H + "/" + x));
    for (auto x : {"", "Library", "Library/Caches", "Library/Logs", "Library/Application Support", "Library/Application Support/Cache", "Library/Application Support/Code", "Library/Application Support/Code/User", "Library/Caches/com.apple.Safari",
                   "Library/Caches/CloudKit", "Library/Caches/JetBrains", "Library/Caches/JetBrains/IntelliJIdea2025.1", "Library/Caches/Google/AndroidStudio2025.1", "Library/Caches/ms-playwright", "Library/Containers/com.apple.mail/Data/Library/Caches",
                   "Library/Containers/com.foo/Data", "Library/Containers/com.foo/Data/Documents/Cache", "Library/Group Containers/group.com.apple.notes/Library/Caches", "Library/Keychains/Cache", "Library/Mobile Documents/x/Cache", "Library/Messages/Caches/x",
                   "Library/Application Support/MobileSync/Backup/Cache", "Documents/Cache", "Desktop/caches", ".ssh/cache", ".cache", ".Trash/x/cache", "Library/Caches/Foo/../../Documents", "Library/Caches/./Foo", "Library/Caches//Foo", "Library/Logs/DiagnosticReports"}) CHECK(!e.allowed(H + "/" + x));
    CHECK(!e.allowed("/Library/Caches/Foo")); CHECK(!e.allowed("/")); CHECK(!e.allowed(H)); CHECK(!e.allowed(H + "x/Library/Caches/Foo"));

    // links are never followed, not even when the cache itself or a folder above it is one
    put("Precious/wedding.jpg"); put("Library/Caches/Foo/a/b"); put("Library/Caches/Foo/c"); symlink((H + "/Precious").c_str(), (H + "/Library/Caches/Foo/link").c_str()); symlink((H + "/Precious").c_str(), (H + "/Library/Caches/Linked").c_str());
    Engine::Swept s; e.sweep(H + "/Library/Caches/Foo", true, s, nullptr, nullptr); CHECK(s.files == 2 && s.bytes >= 10000 && has("Library/Caches/Foo/a/b"));
    s = {}; e.sweep(H + "/Library/Caches/Foo", false, s, nullptr, nullptr); CHECK(s.files == 2); CHECK(has("Library/Caches/Foo") && !has("Library/Caches/Foo/a") && !has("Library/Caches/Foo/c") && has("Precious/wedding.jpg") && has("Library/Caches/Foo/link"));
    s = {}; e.sweep(H + "/Library/Caches/Linked", false, s, nullptr, nullptr); CHECK(s.files == 0 && s.skipped == 1 && has("Precious/wedding.jpg"));
    put("Elsewhere/Foo/Data/Library/Caches/x"); mkdir((H + "/Library/Containers").c_str(), 0755); symlink((H + "/Elsewhere/Foo").c_str(), (H + "/Library/Containers/com.linked.app").c_str());
    s = {}; e.sweep(H + "/Library/Containers/com.linked.app/Data/Library/Caches", false, s, nullptr, nullptr); CHECK(s.files == 0 && has("Elsewhere/Foo/Data/Library/Caches/x"));
    s = {}; e.sweep(H + "/Documents", false, s, nullptr, nullptr); CHECK(s.files == 0);
    unlink((H + "/Library/Caches/Linked").c_str());

    // measuring
    put("Library/Application Support/Google/Chrome/Default/Bookmarks", 3); put("Library/Application Support/Google/Chrome/Default/Code Cache/js/x", 4); put("Library/Caches/Google/Chrome/Default/Cache/y", 6);
    put("Library/Application Support/Code/User/settings", 1); put(".vscode/extensions/big", 40); put("Library/Caches/com.microsoft.VSCode.ShipIt/z", 2); put("Library/Containers/com.zorbit.player.helper/Data/Library/Caches/q", 5);
    put("Library/Containers/com.zorbit.player/Data/Documents/save", 2); put("Library/Group Containers/AB12CD34EF.odd.shared.name/n", 3); put("Library/Caches/com.apple.Safari/w", 9); put("Library/Developer/Xcode/DerivedData/d", 7);
    put("Library/Application Support/Gone App/data", 8); put(".npm/_cacache/c", 3); put(".ssh/id", 2); put("Library/Caches/com.progotify.test/own", 5); put("Documents/thesis", 5);
    link((H + "/.vscode/extensions/big").c_str(), (H + "/.vscode/extensions/same").c_str());
    CHECK(e.handle("GET", "data", "").status == 409); e.first(); Answer d = e.handle("GET", "data", ""); CHECK(d.status == 200); string j = d.body;
    string c = app(j, "Google Chrome"), v = app(j, "Visual Studio Code"), z = app(j, "Zorbit Player");
    CHECK(size(c, "r", 2) && size(c.substr(c.find("\"r\":")), "s", 15) && size(c, "cache", 10));
    CHECK(in(v, "Application Support/Code") && in(v, ".vscode") && in(v, "ShipIt") && size(v.substr(v.find("\"r\":")), "s", 45));
    CHECK(size(z, "cache", 5) && size(z.substr(z.find("\"r\":")), "s", 9)); CHECK(in(app(j, "Notes Plus"), "odd.shared.name")); CHECK(in(app(j, "Xcode"), "Library/Developer"));
    CHECK(in(app(j, "Gone App"), "\"t\":\"left\"")); CHECK(size(app(j, "npm"), "cache", 3)); CHECK(in(app(j, "macOS"), "com.apple.Safari") && !in(app(j, "macOS"), "\"cache\":"));
    CHECK(!in(j, "progotify.test") && !in(j, "thesis")); CHECK(in(j, "\"os\":\"mac\""));

    // the requests of the page
    auto id = [&](const string &n) { string x = app(e.handle("GET", "data", "").body, n); return x.substr(5, x.find(',') - 5); }; auto gen = [&] { string x = e.handle("GET", "data", "").body; size_t i = x.find("\"gen\":") + 6; return x.substr(i, x.find(',', i) - i); };
    auto wait = [&] { for (int i = 0; i < 400; i++) { string x = e.handle("GET", "progress", "").body; if (in(x, "\"state\":\"done\"") || in(x, "error")) return x; usleep(25000); } return string("timeout"); };
    { string k = e.handle("GET", "disk", "").body; CHECK(in(k, "\"top\":[{\"n\":") && in(k, "Google Chrome") && !in(k, "Gone App") && !in(k, "\"size\":0,")); }
    string g = gen(), chrome = id("Google Chrome"), zor = id("Zorbit Player"); string pl = e.handle("GET", "plan", g).body; CHECK(size(pl, "z", 10) && !in(pl, "macOS") && !in(pl, "Gone App"));
    CHECK(e.handle("POST", "clean/" + chrome, "999").status == 409); CHECK(e.handle("GET", "clean/" + chrome, g).status == 404); CHECK(e.handle("POST", "clean/x", g).status == 404); CHECK(e.handle("POST", "clean/", g).status == 404); CHECK(e.handle("POST", "nothing", g).status == 404);
    CHECK(e.handle("POST", "open/0", g).status == 204 && !shown.empty()); CHECK(e.handle("POST", "open/0", "999").status == 409); CHECK(e.handle("POST", "open/99999", g).status == 404);
    open = {{42, H + "/Applications/Zorbit Player.app/Contents/MacOS/Zorbit Player", true}}; CHECK(in(e.handle("GET", "running", g).body, "\"" + zor + "\":{\"exe\":[\"Zorbit Player\"],\"win\":true}"));
    CHECK(e.handle("POST", "clean/" + chrome + "," + zor, g).status == 204); string x = wait(); CHECK(in(x, "done") && size(x, "z", 10) && in(x, "\"run\":true"));
    CHECK(has("Library/Application Support/Google/Chrome/Default/Bookmarks") && !has("Library/Caches/Google/Chrome/Default") && has("Library/Caches/Google/Chrome") && !has("Library/Application Support/Google/Chrome/Default/Code Cache/js"));
    CHECK(has("Library/Containers/com.zorbit.player.helper/Data/Library/Caches/q")); CHECK(has("Library/Caches/com.apple.Safari/w")); CHECK(has(".ssh/id") && has("Documents/thesis"));
    CHECK(gen() != g); g = gen(); CHECK(size(app(e.handle("GET", "data", "").body, "Google Chrome").substr(app(e.handle("GET", "data", "").body, "Google Chrome").find("\"r\":")), "s", 5));
    CHECK(in(e.handle("POST", "close/" + id("Zorbit Player"), g).body, "false") && stopped.empty()); CHECK(in(e.handle("POST", "kill/" + id("Zorbit Player"), g).body, "true") && stopped.size() == 1);
    apps.erase(apps.begin() + 2); put("Library/Application Support/Code/User/more", 5); CHECK(e.handle("POST", "refresh", "").status == 204); CHECK(in(wait(), "done")); j = e.handle("GET", "data", "").body;
    CHECK(app(j, "Zorbit Player").empty() && size(app(j, "Visual Studio Code").substr(app(j, "Visual Studio Code").find("\"r\":")), "s", 50));
    // for developers: only what a project can make again, never what somebody wrote
    auto junk = [&](const string &x) { string k; return e.junk(H + "/" + x, k) ? k : string("-"); };
    auto text = [&](const string &p, const string &s) { put(p); std::ofstream(H + "/" + p) << s; };
    auto git = [&](const string &d, const string &c) { return system(("cd '" + H + "/" + d + "' && git -c user.name=t -c user.email=t@t " + c + " >/dev/null 2>&1").c_str()) == 0; };
    put("dev/web/package.json"); put("dev/web/src/index.js"); put("dev/web/node_modules/lib/a.js", 4); put("dev/web/node_modules/lib/node_modules/b/package.json"); put("dev/web/.next/x", 2); put("dev/web/build/mine", 2); put("dev/web/dist/out", 2);
    symlink((H + "/Precious").c_str(), (H + "/dev/web/node_modules/link").c_str());
    CHECK(junk("dev/web/node_modules") == "pkg" && junk("dev/web/.next") == "build" && junk("dev/web/src") == "-" && junk("dev/web") == "-"); CHECK(junk("dev/web/node_modules/lib/node_modules") == "-");
    CHECK(junk("dev/web/build") == "-" && junk("dev/web/dist") == "-");                       // nothing says these are made by a tool
    text("dev/web/.gitignore", "node_modules\n/dist/\n# build\n.next\n"); CHECK(junk("dev/web/dist") == "build" && junk("dev/web/build") == "-");
    text("dev/web/.gitignore", "dist\n!dist/keep\n"); CHECK(junk("dev/web/dist") == "-"); text("dev/web/.gitignore", "node_modules\ndist\nbuild\n");
    put("dev/loose/node_modules/x", 2); put("dev/loose/target/x", 2); put("dev/loose/venv/pyvenv.cfg"); CHECK(junk("dev/loose/node_modules") == "-" && junk("dev/loose/target") == "-" && junk("dev/loose/venv") == "-");
    put("dev/rs/Cargo.toml"); put("dev/rs/target/a"); CHECK(junk("dev/rs/target") == "-"); put("dev/rs/target/CACHEDIR.TAG"); CHECK(junk("dev/rs/target") == "build");
    put("dev/py/requirements.txt"); put("dev/py/.venv/pyvenv.cfg"); put("dev/py/env/secrets"); CHECK(junk("dev/py/.venv") == "venv" && junk("dev/py/env") == "-");
    put("dev/droid/build.gradle.kts"); put("dev/droid/build/x"); put("dev/flut/pubspec.yaml"); put("dev/flut/.dart_tool/x"); CHECK(junk("dev/droid/build") == "build" && junk("dev/flut/.dart_tool") == "build");
    put(".vscode/extensions/tool/package.json"); put(".vscode/extensions/tool/node_modules/x", 2); put("Library/Thing/package.json"); put("Library/Thing/node_modules/x", 2); put("My.app/Contents/package.json"); put("My.app/Contents/node_modules/x", 2);
    CHECK(junk(".vscode/extensions/tool/node_modules") == "-" && junk("Library/Thing/node_modules") == "-" && junk("My.app/Contents/node_modules") == "-" && junk("dev/../dev/web/node_modules") == "-");
    symlink((H + "/dev/web/node_modules").c_str(), (H + "/dev/rs/node_modules").c_str()); put("dev/rs/package.json"); CHECK(junk("dev/rs/node_modules") == "-");
    // saved in git, or a repository of its own: left alone
    put("dev/saved/package.json"); put("dev/saved/node_modules/x", 2); put("dev/saved/sub/package.json"); put("dev/saved/sub/node_modules/y", 2); text("dev/saved/.gitignore", "dist\n"); put("dev/saved/dist/z", 2);
    CHECK(git("dev/saved", "init") && git("dev/saved", "add package.json node_modules")); CHECK(junk("dev/saved/node_modules") == "-" && junk("dev/saved/sub/node_modules") == "pkg" && junk("dev/saved/dist") == "build");
    CHECK(git("dev/saved", "add -f dist") && junk("dev/saved/dist") == "-"); CHECK(git("dev/saved", "rm -r --cached dist") && junk("dev/saved/dist") == "build");
    CHECK(git("dev/saved", "update-index --index-version 4") && junk("dev/saved/sub/node_modules") == "-"); CHECK(git("dev/saved", "update-index --index-version 2") && junk("dev/saved/sub/node_modules") == "pkg");
    CHECK(git("dev/saved", "commit -m x") && git("dev/saved", "worktree add ../tree")); put("dev/tree/sub/package.json"); put("dev/tree/sub/node_modules/y"); CHECK(junk("dev/tree/node_modules") == "-" && junk("dev/tree/sub/node_modules") == "pkg");
    put("dev/web/dist/.git"); CHECK(junk("dev/web/dist") == "-"); unlink((H + "/dev/web/dist/.git").c_str());

    CHECK(e.handle("GET", "dev", g).status == 409 && e.handle("POST", "devclean/0/0", g).status == 409); open = {{7, "/usr/bin/node", false, H + "/dev/saved/sub"}, {8, "/bin/zsh", false, H + "/dev/web"}};
    CHECK(e.handle("POST", "dev", g).status == 204); CHECK(in(wait(), "done")); j = e.handle("GET", "dev", g).body;
    CHECK(in(j, "~/dev/web/node_modules\"") && in(j, "~/dev/web/dist") && !in(j, ".vscode") && !in(j, "Library") && !in(j, "loose") && !in(j, "~/dev/saved/node_modules"));
    auto nth = [&](const string &n) { size_t to = j.find("\"~/" + n + "\""); int k = -1; for (size_t i = 0; (i = j.find("{\"n\":", i)) < to; i++) k++; return std::to_string(k); };
    string dg = j.substr(7, j.find(',') - 7), web = nth("dev/web/node_modules"), sub = nth("dev/saved/sub/node_modules"), dist = nth("dev/web/dist");
    CHECK(in(j.substr(j.find("~/dev/saved/sub/node_modules")), "\"run\":[\"node\"]") && e.handle("POST", "devopen/" + dg + "/" + web, g).status == 204 && shown == H + "/dev/web/node_modules");
    CHECK(e.handle("POST", "devclean/999/0", g).status == 409); CHECK(e.handle("POST", "devclean/" + dg + "/9999", g).status == 404); CHECK(e.handle("POST", "devclean/" + dg + "/", g).status == 404); CHECK(e.handle("POST", "devclean/" + dg, g).status == 404);
    text("dev/web/.gitignore", "node_modules\n");                                              // changed after the search: checked again before deleting
    CHECK(e.handle("POST", "devclean/" + dg + "/" + web + "," + sub + "," + dist, g).status == 204); x = wait(); CHECK(in(x, "done") && size(x, "z", 4) && in(x, "\"run\":true"));
    CHECK(!has("dev/web/node_modules") && has("dev/web/src/index.js") && has("dev/web/package.json") && has("dev/web/build/mine") && has("dev/web/dist/out") && has("dev/saved/sub/node_modules/y") && has("Precious/wedding.jpg"));
    CHECK(e.handle("POST", "devclean/" + dg + "/" + web, g).status == 409);                    // a list is good for one time
    if (system(("rm -rf '" + H + "'").c_str())) return 1;
    printf("%d checks, %d failed\n", done, bad); return bad ? 1 : 0;
}
