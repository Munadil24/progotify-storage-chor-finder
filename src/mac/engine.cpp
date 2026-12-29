#include "engine.h"
#include <algorithm>
#include <cctype>
#include <cerrno>
#include <chrono>
#include <climits>
#include <condition_variable>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <deque>
#include <dirent.h>
#include <fcntl.h>
#include <fnmatch.h>
#include <map>
#include <set>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <thread>
#include <unistd.h>
#include <unordered_map>
#include <unordered_set>
using std::string; using std::vector;
typedef long long ll;
typedef std::unordered_set<string> Set;

// ------------------------------------------------------------------ text
static string lower(string s) { for (char &c : s) if (c >= 'A' && c <= 'Z') c += 32; return s; }
static bool starts(const string &s, const string &p) { return s.compare(0, p.size(), p) == 0; }
static bool ends(const string &s, const string &p) { return s.size() >= p.size() && s.compare(s.size() - p.size(), p.size(), p) == 0; }
static string base(const string &p) { size_t i = p.rfind('/'); return i == string::npos ? p : p.substr(i + 1); }
static string dir(const string &p) { size_t i = p.rfind('/'); return i == string::npos ? "" : p.substr(0, i); }
static vector<string> split(const string &s, char c) {
    vector<string> r; size_t a = 0;
    for (size_t b; (b = s.find(c, a)) != string::npos; a = b + 1) r.push_back(s.substr(a, b - a));
    r.push_back(s.substr(a)); return r;
}
static Set words(const char *s) { Set r; string w; for (; ; s++) { if (*s && *s != ' ') w += *s; else { if (!w.empty()) r.insert(w); w.clear(); if (!*s) break; } } return r; }
static string comp(const string &s) { string r; for (unsigned char c : lower(s)) if (isalnum(c) || c > 127) r += c; return r; }   // letters and digits only
static string clean(const string &s) {                               // a name without versions and remarks in brackets
    string t; int d = 0;
    for (char c : s) { if (c == '(' || c == '[') d++; else if (c == ')' || c == ']') { if (d) d--; } else if (!d) t += c == '_' || c == '-' ? ' ' : c; }
    string r;
    for (auto &w : split(t, ' ')) {
        bool v = !w.empty() && (isdigit((unsigned char)w[0]) || (w[0] == 'v' && w.size() > 1 && isdigit((unsigned char)w[1])));
        if (w.empty() || (v && !r.empty())) continue;
        r += (r.empty() ? "" : " ") + w;
    }
    return r.empty() ? s : r;
}
static string quote(const string &s) {
    string r = "\""; char b[8];
    for (size_t i = 0; i < s.size(); i++) {
        unsigned char c = s[i];
        if (c == '"' || c == '\\') { r += '\\'; r += c; }
        else if (c < 32 || c == '<' || c == 127) { snprintf(b, sizeof b, "\\u%04x", c); r += b; }
        else if (c < 128) r += c;
        else {                                                        // keep only complete UTF-8 characters
            int n = c >= 0xF0 && c < 0xF5 ? 3 : c >= 0xE0 ? 2 : c >= 0xC2 ? 1 : 0; bool ok = n && c < 0xF5 && i + n < s.size() + 0;
            for (int k = 1; ok && k <= n; k++) ok = ((unsigned char)s[i + k] & 0xC0) == 0x80;
            if (ok) { r.append(s, i, n + 1); i += n; } else r += '?';
        }
    }
    return r + "\"";
}

// ------------------------------------------------------------------ names
// folders inside an app's own data that hold only disposable files
static const Set CACHE = [] { Set s = words("cache caches gpucache cacheddata cache_data cachestorage shadercache grshadercache graphitedawncache dawncache "
    "dawngraphitecache dawnwebgpucache logs crashpad cachedextensionvsixs cachedextensions cachedprofilesdata cache2 startupcache component_crx_cache "
    "extensions_crx_cache _cacache npm-cache go-build electron-builder node-gyp");
    for (auto x : {"code cache", "crash reports", "media cache", "media cache files"}) s.insert(x);
    return s; }();
// never touched, whatever they are called
static const Set SECRET = words(".ssh .gnupg .aws .azure .kube");
static const Set NEVER = [] { Set s = words("keychains mobilesync cloudstorage metadata preferences cloudkit accounts passes messages mail photos calendars"); s.insert("mobile documents"); return s; }();
// in ~/Library/Caches, but holding things people miss: local history of an editor, downloaded browsers
static const Set KEEP = words("jetbrains ms-playwright ms-playwright-go androidstudio");
// folders of macOS that do not carry Apple's name
static const Set APPLE = [] { Set s = words("apple addressbook callhistorydb callhistorytransactions cloudkit clouddocs crashreporter dock facetime fileprovider icloud knowledge "
    "knowledge-agent networkserviceproxy stickies syncservices differentialprivacy icdd tipsd contextstoreagent homeenergyd transparencyd accessibility animoji "
    "familycircle familycircled geoservices passkit gamekit sirittsservice askpermissiond storeaccountd amsaccountsd icloudmailagent locationaccessstored "
    "diagnosticreports coresimulator privatecloudcomputed siritts photosupgrade translation videosubscriptionsd identityservicesd callservicesd routined "
    "adinfo feedbacklogger mediaanalysisd storekitagent bookkeeper triald duetexpertcenter intelligenceplatform assistant suggestions launchservices "
    "iconservices.agent iconservices.store dtrace mcxtools sharingd accessibilityvisualsagent swcd parsecd remindd");
    for (auto x : {"app store", "screen sharing", "script editor", "image capture", "bluetooth"}) s.insert(x);
    return s; }();
static const Set VENDORS = words("google microsoft adobe mozilla jetbrains bravesoftware blackmagicdesign bytedance tencent epicgames ubisoft electronicarts autodesk corel "
    "wondershare macpaw logitech logioptionsplus samsung sony vmware oracle amazon unity unity3d steinberg nativeinstruments waves affinity serif maxon foxitsoftware kingsoft opera");
static const Set GENERIC = words("app application update updater helper common data bin tools software client desktop studio pro free core runtime driver games game media video audio photo music "
    "mac macos osx default temp cache config local shared service agent launcher installer electron");
static const Set NOVENDOR = words("com.github com.electron io.github com.app org.app com.company com.yourcompany co.app net.app com.google com.microsoft com.adobe com.apple");
// folders whose name does not resemble the app that fills them.  A Application Support, C Caches, G Logs, H home, L ~/Library
struct Alias { const char *id, *folders; };
static const Alias ALIAS[] = {
    {"com.google.chrome", "A/google/chrome|A/google/googleupdater|C/google/chrome"}, {"com.google.drivefs", "A/google/drivefs"},
    {"com.microsoft.vscode", "A/code|H/.vscode|H/.vscode-shared"}, {"com.microsoft.edgemac", "A/microsoft edge|C/microsoft edge"},
    {"com.todesktop.230313mzl4w4u92", "A/cursor|H/.cursor|C/cursor*"}, {"com.exafunction.windsurf", "A/windsurf|H/.codeium|H/.windsurf"},
    {"com.google.antigravity", "A/antigravity*|H/.antigravity*|H/.gemini"}, {"com.anthropic.claude", "A/claude*|H/.claude*|C/claude*|G/claude*"},
    {"com.google.android.studio", "A/google/androidstudio*|C/google/androidstudio*|G/google/androidstudio*|L/android|H/.android|H/.gradle|H/.kotlin|H/.m2"},
    {"com.docker.docker", "H/.docker|A/docker*|G/docker*"}, {"com.apple.dt.xcode", "L/developer|C/org.swift.swiftpm"},
    {"org.mozilla.firefox", "A/firefox|A/mozilla|C/firefox|C/mozilla"}, {"us.zoom.xos", "A/zoom.us|G/zoom.us"}, {"com.brave.browser", "A/bravesoftware|C/bravesoftware"},
    {"com.electron.ollama", "H/.ollama|A/ollama"}, {"com.ollama", "H/.ollama|A/ollama"}, {"ai.elementlabs.lmstudio", "H/.lmstudio|H/.cache/lm-studio|A/lm studio"},
    {"com.obsproject.obs-studio", "A/obs-studio"}, {"com.operasoftware.opera", "A/com.operasoftware.opera*"}, {"com.valvesoftware.steam", "A/steam"},
    {"com.epicgames.epicgameslauncher", "A/epic|G/unreal engine|A/unreal engine"}, {"com.unity3d.unityhub", "A/unityhub|A/unity|G/unity|C/unity"},
    {"org.virtualbox.app.virtualbox", "L/virtualbox"}, {"com.mongodb.compass", "A/mongodb compass|H/.mongodb"}, {"com.tinyspeck.slackmacgap", "A/slack"},
    {"com.hnc.discord", "A/discord"}, {"com.spotify.client", "A/spotify"}, {"notion.id", "A/notion"}, {"com.blackmagic-design.davinciresolve", "A/blackmagic design"},
    {"homebrew", "C/homebrew|G/homebrew"},
};
static const std::map<string, const char *> KNOWN = {
    {"user data", "ব্রাউজারের বুকমার্ক, সেভ করা পাসওয়ার্ড ও লগইন এখানে থাকে।"},
    {"extensions", "ইনস্টল করা এক্সটেনশন। মুছলে আবার ইনস্টল করতে হবে।"},
    {"indexeddb", "অ্যাপের জমা ডেটা, যেমন চ্যাট বা অফলাইন ফাইল।"},
    {"local storage", "লগইন ও সেটিংস এখানে থাকে।"},
    {"workspacestorage", "প্রজেক্ট অনুযায়ী এডিটরের সেভ করা অবস্থা ও ইতিহাস।"},
    {"globalstorage", "এক্সটেনশনের সেটিংস ও লগইন।"},
    {"mobilesync", "iPhone বা iPad-এর ব্যাকআপ। মুছলে ব্যাকআপটা আর পাবেন না।"},
    {"deriveddata", "Xcode-এর বিল্ড ফাইল। মুছলে পরের বিল্ডে আবার বানাবে, তাতে সময় লাগবে।"},
    {"coresimulator", "iPhone সিমুলেটর। মুছলে সিমুলেটর ও তার ভিতরের ডেটা হারাবে।"},
    {"archives", "Xcode-এ আর্কাইভ করা অ্যাপ। মুছলে আর ফেরত পাবেন না।"},
    {"ios devicesupport", "iPhone জুড়ে ডিবাগ করতে লাগে। মুছলে ফোন জুড়লে আবার তৈরি হবে।"},
    {"avd", "Android ইমুলেটর। মুছলে ইমুলেটর ও তার ভিতরের ডেটা হারাবে।"},
    {"sdk", "Android অ্যাপ বানাতে লাগে। মুছলে আবার ডাউনলোড করতে হবে।"},
    {".gradle", "Android প্রজেক্ট বিল্ড করতে লাগে। মুছলে পরের বিল্ডে আবার ডাউনলোড হবে।"},
    {".m2", "Java প্রজেক্টের লাইব্রেরি। মুছলে আবার ডাউনলোড হবে।"},
    {".ollama", "ডাউনলোড করা AI মডেল। মুছলে আবার নামাতে হবে।"},
    {".lmstudio", "ডাউনলোড করা AI মডেল ও চ্যাট।"},
    {"huggingface", "ডাউনলোড করা AI মডেল। মুছলে আবার নামাতে হবে।"},
    {"whisper", "ডাউনলোড করা AI মডেল। মুছলে আবার নামাতে হবে।"},
    {"jetbrains", "এডিটরের ক্যাশ, তবে ফাইলের লোকাল হিস্ট্রিও এখানে থাকে।"},
    {"ms-playwright", "ব্রাউজার অটোমেশনের জন্য নামানো ব্রাউজার। মুছলে আবার নামাতে হবে।"},
    {"docker.raw", "ভার্চুয়াল ডিস্ক। মুছলে ভিতরের সব কন্টেইনার, ইমেজ ও ফাইল হারাবে।"},
};

// ------------------------------------------------------------------ one measurement
enum Cat { INSTALL, DATA, CACHES };
static const char *CATS[] = {"install", "data", "cache"};
struct Node {
    string name; int cat; bool file = false; std::atomic<ll> size{0}, count{0};      // of the files right here
    vector<std::unique_ptr<Node>> kids; ll all = 0, n = 0; int sig = -1, open = -1;
    Node(string s, int c) : name(std::move(s)), cat(c) {}
};
struct App { string name, kind, version, publisher, id, note; std::set<string> ids; };
struct Root { string path; int app, cat; bool guess; std::unique_ptr<Node> node; };
struct Scan {
    vector<App> apps; vector<Root> roots; std::unordered_map<string, int> owned;       // lower-case path -> root, -1: not counted
    vector<std::pair<int, string>> greens; vector<std::pair<string, bool>> open; vector<std::pair<int, string>> sigs;
    std::atomic<ll> denied{0}; std::mutex mu; std::set<std::pair<ll, ll>> links; int gen = 0; string json;
    bool has(const string &p) const { return owned.count(lower(p)); }
};

static const int MAXD = 6; static const ll BIG = 30 << 20;
static bool isDir(const string &p) { struct stat s; return !lstat(p.c_str(), &s) && S_ISDIR(s.st_mode); }
static vector<string> subdirs(const string &p) {
    vector<string> r; DIR *d = opendir(p.c_str()); if (!d) return r;
    while (dirent *e = readdir(d)) {
        struct stat s; string n = e->d_name;
        if (n != "." && n != ".." && !fstatat(dirfd(d), e->d_name, &s, AT_SYMLINK_NOFOLLOW) && S_ISDIR(s.st_mode)) r.push_back(n);
    }
    closedir(d); std::sort(r.begin(), r.end()); return r;
}

Engine::Engine(Platform p) : pf(std::move(p)) {
    char b[PATH_MAX]; if (realpath(pf.home.c_str(), b)) pf.home = b;
}

// The one place that decides whether a folder may be emptied. Only the person's own caches and logs, never anything of macOS.
bool Engine::allowed(const string &path) const {
    if (path.size() <= pf.home.size() + 1 || lower(path.substr(0, pf.home.size() + 1)) != lower(pf.home + "/")) return false;
    vector<string> c = split(lower(path.substr(pf.home.size() + 1)), '/'); size_t n = c.size();
    for (auto &x : c) if (x.empty() || x == "." || x == ".." || starts(x, "com.apple.") || x.find(".com.apple.") != string::npos || SECRET.count(x) || NEVER.count(x)) return false;
    bool named = CACHE.count(c[n - 1]);
    if (c[0][0] == '.') return n >= 2 && c[0] != ".trash" && named;                     // ~/.npm/_cacache, ~/.gradle/caches
    if (c[0] != "library" || n < 3) return false;
    if (c[1] == "caches" || c[1] == "logs") {
        for (size_t i = 2; i < n; i++) for (auto &k : KEEP) if (starts(c[i], k)) return false;
        return !APPLE.count(c[2]);
    }
    if (c[1] == "application support") return n >= 4 && named && !APPLE.count(c[2]);
    if (c[1] == "containers") return n >= 6 && c[3] == "data" && c[4] == "library" && ((n == 6 && (c[5] == "caches" || c[5] == "logs")) || (n > 7 && c[5] == "application support" && named));
    if (c[1] == "group containers") return n == 5 && c[3] == "library" && c[4] == "caches";
    return false;
}

// ------------------------------------------------------------------ which app does a folder belong to?
struct Matcher {
    Scan &s; std::unordered_map<string, vector<int>> names, vendor2, vendor; std::unordered_map<string, int> groups;
    vector<std::pair<string, int>> longNames; vector<std::pair<string, int>> alias;
    explicit Matcher(Scan &sc, const vector<AppInfo> &info) : s(sc) {
        for (size_t i = 0; i < s.apps.size(); i++) {
            App &a = s.apps[i]; string c = clean(a.name); auto w = split(c, ' '), id = split(lower(a.id), '.');
            std::set<string> ids{comp(a.name), comp(c)};
            if (w.size() > 1 && VENDORS.count(comp(w[0]))) ids.insert(comp(c.substr(w[0].size() + 1)));
            if (i < info.size()) for (auto &p : info[i].programs) ids.insert(comp(p));
            if (id.size() > 2 && id.back().size() > 3) ids.insert(comp(id.back()));
            for (auto &x : ids) if (x.size() > 1 && (x == comp(a.name) || (!GENERIC.count(x) && !VENDORS.count(x)))) {
                a.ids.insert(x); names[x].push_back((int)i); if (x.size() >= 5) longNames.push_back({x, (int)i});
            }
            if (id.size() > 1) { vendor2[id[0] + "." + id[1]].push_back((int)i); if (id[1].size() > 2 && !GENERIC.count(id[1])) vendor[comp(id[1])].push_back((int)i); }
            if (i < info.size()) for (auto &g : info[i].groups) groups.insert({lower(g), (int)i});
            for (auto &al : ALIAS) if (lower(a.id) == al.id || starts(lower(a.id), string(al.id) + ".")) for (auto &f : split(al.folders, '|')) alias.push_back({f, (int)i});
        }
    }
    int byAlias(const string &key) const { for (auto &a : alias) if (a.first == key || !fnmatch(a.first.c_str(), key.c_str(), 0)) return a.second; return -1; }
    static string strip(const string &name) {                        // the bundle id inside a folder name
        string n = name; if (ends(lower(n), ".savedstate")) n.resize(n.size() - 11);
        size_t d = n.find('.');
        if (d == 10 && std::all_of(n.begin(), n.begin() + 10, [](unsigned char c) { return isdigit(c) || isupper(c); })) n = n.substr(11);
        n = lower(n); if (starts(n, "group.")) n = n.substr(6);
        return n;
    }
    static bool apple(const string &name) { string n = strip(name); return starts(n, "com.apple.") || n == "com.apple" || starts(n, "systemgroup.com.apple") || APPLE.count(n) || starts(n, "is.workflow."); }
    int byId(const string &name) const {
        auto g = groups.find(lower(name)); if (g != groups.end()) return g->second;
        string n = strip(name); int best = -1; size_t len = 0;
        if (n.find('.') == string::npos) return -1;
        for (size_t i = 0; i < s.apps.size(); i++) {
            string id = lower(s.apps[i].id);
            if (id.size() > len && id.find('.') != string::npos && (n == id || starts(n, id + "."))) { best = (int)i; len = id.size(); }
        }
        return best;
    }
    int byName(const string &name) const {
        for (auto &c : {comp(name), comp(clean(name))}) {
            auto f = names.find(c); if (f == names.end()) continue;
            for (int i : f->second) if (comp(s.apps[i].name) == c) return i;
            return f->second[0];
        }
        return -1;
    }
    int guess(const string &name) const {
        string n = strip(name); auto p = split(n, '.');
        if (p.size() > 2) {
            auto v = vendor2.find(p[0] + "." + p[1]); if (v != vendor2.end() && v->second.size() == 1 && !NOVENDOR.count(v->first)) return v->second[0];
            auto f = names.find(comp(p.back())); if (f != names.end() && p.back().size() > 3 && !GENERIC.count(p.back())) return f->second[0];
        }
        string c = comp(clean(n)); if (c.size() < 5 || GENERIC.count(c) || VENDORS.count(c)) return -1;
        int best = -1; double r0 = .5;
        for (auto &l : longNames) if (starts(c, l.first) || starts(l.first, c)) {
            double r = (double)std::min(c.size(), l.first.size()) / std::max(c.size(), l.first.size()); if (r > r0) { r0 = r; best = l.second; }
        }
        return best;
    }
};

std::shared_ptr<Scan> Engine::measure() {
    auto t0 = std::chrono::steady_clock::now();
    auto sp = std::make_shared<Scan>(); Scan &s = *sp; files = 0;
    vector<AppInfo> info = pf.apps();
    for (auto &a : info) s.apps.push_back({a.name, a.system ? "sys" : "app", a.version, a.publisher, a.id, "", {}});
    vector<string> brew; for (auto &b : pf.brew) if (isDir(b)) brew.push_back(b);
    int brewApp = -1; if (!brew.empty()) { brewApp = (int)s.apps.size(); s.apps.push_back({"Homebrew", "app", "", "", "homebrew", "", {}}); }
    int mac = -1; std::unordered_map<string, int> rest;
    for (auto &p : pf.own) s.owned[lower(p)] = -1;
    auto add = [&](const string &path, int app, int cat, bool guess) {
        if (s.has(path) || !isDir(path)) return;
        if (cat == DATA && allowed(path)) { cat = CACHES; s.greens.push_back({(int)s.roots.size(), path}); }
        s.owned[lower(path)] = (int)s.roots.size(); s.roots.push_back({path, app, cat, guess, std::unique_ptr<Node>(new Node(path, cat))});
    };
    // the apps themselves; an app that sits in a folder of its own takes that whole folder along
    std::map<string, int> share; auto top = [&](const string &p) {
        for (auto &f : pf.appFolders) if (starts(p, f + "/")) { string r = p.substr(f.size() + 1); size_t i = r.find('/'); if (i != string::npos && r.substr(0, i) != "Utilities") return f + "/" + r.substr(0, i); }
        return p; };
    for (auto &a : info) share[top(a.path)]++;
    for (size_t i = 0; i < info.size(); i++) { string t = top(info[i].path); add(share[t] == 1 ? t : info[i].path, (int)i, INSTALL, false); }
    for (auto &b : brew) add(b, brewApp, INSTALL, false);

    Matcher m(s, info);
    auto leftover = [&](const string &path, const string &name, bool sys) {
        if (sys) { if (mac < 0) { mac = (int)s.apps.size(); s.apps.push_back({"macOS", "sys", "", "Apple", "", "", {}}); } add(path, mac, DATA, false); return; }
        string label = name[0] == '.' && name.size() > 1 ? name.substr(1) : name, k = comp(label); if (k.empty()) k = label;
        auto f = rest.find(k); int i;
        if (f == rest.end()) { i = rest[k] = (int)s.apps.size(); s.apps.push_back({lower(name) == "mobilesync" ? "iPhone বা iPad-এর ব্যাকআপ" : label, "left", "", "", "", "", {}}); } else i = f->second;
        add(path, i, DATA, false);
    };
    std::function<void(char, const string &, const string &, int, const string &)> assign = [&](char letter, const string &folder, const string &rel, int depth, const string &vend) {
        for (auto &name : subdirs(folder)) {
            string low = lower(name), path = folder + "/" + name, r = rel + "/" + low;
            if (s.has(path)) continue;
            if (letter == 'H' && !depth && (low[0] != '.' || low == ".trash")) continue;
            int i = m.byAlias(string(1, letter) + r); if (i < 0) i = m.byId(name);
            if (i >= 0) { add(path, i, DATA, false); continue; }
            if (low != "mobilesync" && Matcher::apple(name)) { leftover(path, name, true); continue; }
            string c = comp(name);
            if (!depth && (VENDORS.count(c) || low == ".cache" || low == ".config" || low == ".local" || (m.vendor.count(c) && m.byName(name) < 0))) { assign(letter, path, r, 1, c); continue; }
            if ((i = m.byName(name)) >= 0) { add(path, i, DATA, false); continue; }
            if ((i = m.guess(name)) >= 0) { add(path, i, DATA, true); continue; }
            if (depth) { auto v = m.vendor.find(vend); if (v != m.vendor.end() && v->second.size() == 1) { add(path, v->second[0], DATA, true); continue; } }
            leftover(path, name, false);
        }
    };
    string L = pf.home + "/Library";
    for (auto &a : m.alias) if (a.first[0] == 'L') for (auto &d : subdirs(L)) if ("L/" + lower(d) == a.first) add(L + "/" + d, a.second, DATA, false);
    assign('A', L + "/Application Support", "", 0, ""); assign('C', L + "/Caches", "", 0, ""); assign('G', L + "/Logs", "", 0, "");
    for (auto d : {"Containers", "Group Containers", "HTTPStorages", "WebKit", "Saved Application State", "Application Scripts"}) assign('X', L + "/" + d, "", 0, "");
    for (auto d : {"Developer", "Android", "pnpm", "Python", "Java", "Arduino15"}) if (isDir(L + "/" + d) && !s.has(L + "/" + d)) leftover(L + "/" + d, d, false);
    assign('H', pf.home, "", 0, "");
    assign('A', pf.library + "/Application Support", "", 0, ""); assign('C', pf.library + "/Caches", "", 0, ""); assign('G', pf.library + "/Logs", "", 0, "");

    // measure, several folders at a time
    struct Task { string path; Node *node; int root, depth, cat; ll dev; };
    std::deque<Task> q; std::mutex qm; std::condition_variable cv; int busy = 0;
    for (size_t i = 0; i < s.roots.size(); i++) { struct stat st; if (!lstat(s.roots[i].path.c_str(), &st)) q.push_back({s.roots[i].path, s.roots[i].node.get(), (int)i, 0, s.roots[i].cat, (ll)st.st_dev}); }
    auto look = [&](const Task &t, vector<Task> &found) {
        int fd = open(t.path.c_str(), O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC); DIR *d = fd < 0 ? nullptr : fdopendir(fd);
        if (!d) { if (fd >= 0) close(fd); s.denied++; return; }
        ll size = 0, count = 0;
        while (dirent *e = readdir(d)) {
            string n = e->d_name; struct stat st; if (n == "." || n == "..") continue;
            files++;
            if (fstatat(dirfd(d), e->d_name, &st, AT_SYMLINK_NOFOLLOW)) { s.denied++; continue; }
            if (S_ISDIR(st.st_mode)) {
                string p = t.path + "/" + n; if ((ll)st.st_dev != t.dev || s.has(p)) continue;    // another disk, or counted elsewhere
                int cat = t.cat; if (cat == DATA && CACHE.count(lower(n)) && allowed(p)) { cat = CACHES; std::lock_guard<std::mutex> g(s.mu); s.greens.push_back({t.root, p}); }
                Node *to = t.node;
                if (t.depth < MAXD) { std::unique_ptr<Node> k(new Node(n, cat)); to = k.get(); std::lock_guard<std::mutex> g(s.mu); t.node->kids.push_back(std::move(k)); }
                found.push_back({p, to, t.root, t.depth + 1, cat, t.dev});
            } else if (S_ISREG(st.st_mode)) {
                ll z = (ll)st.st_blocks * 512; count++;
                if (st.st_nlink > 1) { std::lock_guard<std::mutex> g(s.mu); if (!s.links.insert({(ll)st.st_dev, (ll)st.st_ino}).second) z = 0; }    // the same file under two names
                size += z;
                if (z >= BIG) { std::unique_ptr<Node> k(new Node(n, t.cat)); k->file = true; k->all = z; k->n = 1; std::lock_guard<std::mutex> g(s.mu); t.node->kids.push_back(std::move(k)); }
            }
        }
        closedir(d); t.node->size += size; t.node->count += count;
    };
    auto work = [&] {
        std::unique_lock<std::mutex> l(qm);
        for (;;) {
            cv.wait(l, [&] { return !q.empty() || !busy; }); if (q.empty()) return;
            Task t = std::move(q.back()); q.pop_back(); busy++; l.unlock();
            vector<Task> found; try { look(t, found); } catch (...) { s.denied++; }
            l.lock(); for (auto &f : found) q.push_back(std::move(f)); busy--; cv.notify_all();
        }
    };
    vector<std::thread> th; for (unsigned i = 0, n = std::max(2u, std::min(12u, std::thread::hardware_concurrency())); i < n; i++) th.emplace_back(work);
    for (auto &t : th) t.join();

    // ---------------------------------------------------------------- is it safe to delete?   0 green, 1 yellow, 2 red
    auto sg = [&](int level, const string &text) { for (size_t i = 0; i < s.sigs.size(); i++) if (s.sigs[i].first == level && s.sigs[i].second == text) return (int)i; s.sigs.push_back({level, text}); return (int)s.sigs.size() - 1; };
    auto appSig = [&](const App &a) {
        if (a.kind == "sys") return sg(2, "macOS-এর নিজের জিনিস, হাত দেবেন না।");
        if (a.id == "homebrew") return sg(1, "Homebrew দিয়ে ইনস্টল করা টুল। দরকার না হলে brew uninstall দিয়ে সরান, হাতে মুছবেন না।");
        return sg(1, "দরকার না হলে Finder-এর Applications থেকে অ্যাপটা Trash-এ নিন। তার ডেটা এখানেই থেকে যায়, চাইলে পরে দেখে মুছতে পারেন।");
    };
    auto classify = [&](const App &a, const string &name, int cat, int parent) {
        string n = lower(name); bool red = parent >= 0 && s.sigs[parent].first == 2;
        if (parent >= 0 && !s.sigs[parent].first) return parent;
        if (cat == CACHES) return sg(0, "ক্যাশ বা লগ। অ্যাপটা বন্ধ করে মুছুন, দরকার হলে নিজেই আবার বানাবে।");
        if (SECRET.count(n)) return sg(2, "সার্ভার ও অ্যাকাউন্টের লগইন কী থাকে। মুছলে অ্যাক্সেস হারাবেন।");
        auto k = KNOWN.find(n); if (cat == DATA && !red && k != KNOWN.end()) return sg(1, k->second);
        if (n == "steamapps" && !red) return sg(1, "ইনস্টল করা গেম। Steam থেকে আনইনস্টল করুন।");
        if (parent >= 0) return parent;
        if (a.kind == "sys" || cat == INSTALL) return cat == INSTALL && a.kind != "sys" ? sg(1, "অ্যাপটা চালাতে লাগে। দরকার না হলে Finder-এর Applications থেকে Trash-এ নিন।") : appSig(a);
        if (a.kind == "left") return sg(1, "কোন অ্যাপের তা জানা যায়নি। আগে খুলে দেখুন, চিনতে না পারলে রেখে দিন।");
        return sg(1, "সেটিংস, লগইন বা সেভ করা কাজ থাকতে পারে। মুছলে সেগুলো হারাবে।");
    };

    // ---------------------------------------------------------------- result
    std::function<void(Node &, vector<ll> &)> roll = [&](Node &x, vector<ll> &cats) {
        if (x.file) return;
        x.all = x.size; x.n = x.count; cats[x.cat] += x.size;
        for (auto &k : x.kids) if (!k->file) { roll(*k, cats); x.all += k->all; x.n += k->n; }
    };
    auto item = [&](const string &n, ll z, ll c, int cat) { return "{\"n\":" + quote(n) + ",\"s\":" + std::to_string(z) + ",\"c\":" + std::to_string(c) + ",\"k\":\"" + CATS[cat] + "\",\"d\":["; };
    std::function<string(const App &, Node &, const string &, ll, int, bool)> tell = [&](const App &a, Node &x, const string &path, ll lim, int parent, bool guess) {
        int sig = classify(a, base(path), x.cat, parent), op = (int)s.open.size(); s.open.push_back({path, x.file});
        string j = item(x.name, x.all, x.n, x.cat);
        vector<Node *> ks; for (auto &k : x.kids) if (k->all >= lim) ks.push_back(k.get());
        std::sort(ks.begin(), ks.end(), [](Node *p, Node *q) { return p->all > q->all; }); if (ks.size() > 40) ks.resize(40);
        ll z = x.all, c = x.n; bool any = false;
        for (Node *k : ks) { j += (any ? "," : "") + tell(a, *k, path + "/" + k->name, lim, sig, false); any = true; z -= k->all; c -= k->n; }
        if (any && z > 0) j += "," + item("", z, std::max(0ll, c), x.cat) + "]}";
        j += "],\"q\":" + std::to_string(sig) + ",\"x\":" + std::to_string(op) + (x.file ? ",\"f\":1" : "") + (guess ? ",\"g\":1" : "") + "}";
        return j;
    };
    vector<vector<int>> per(s.apps.size()); vector<vector<ll>> cats(s.apps.size(), vector<ll>(3, 0));
    for (size_t i = 0; i < s.roots.size(); i++) { Root &r = s.roots[i]; roll(*r.node, cats[r.app]); if (r.node->all) per[r.app].push_back((int)i); }
    vector<std::pair<ll, string>> out;
    for (size_t i = 0; i < s.apps.size(); i++) {
        App &a = s.apps[i]; ll tot = cats[i][0] + cats[i][1] + cats[i][2]; if (a.kind != "app" && tot < 1 << 20) continue;
        ll lim = std::max(256ll << 10, tot / 400), z = 0, c = 0; auto &rs = per[i];
        std::sort(rs.begin(), rs.end(), [&](int p, int q) { return s.roots[p].node->all > s.roots[q].node->all; });
        string d; int go = -1, main = -1, first = -1;
        for (int r : rs) {
            Root &R = s.roots[r]; if (R.node->all < lim && first >= 0) { z += R.node->all; c += R.node->n; continue; }
            int at = (int)s.open.size(); if (R.cat == INSTALL && main < 0) main = at; if (go < 0) go = at;
            size_t was = s.sigs.size(); (void)was; d += (d.empty() ? "" : ",") + tell(a, *R.node, R.path, lim, -1, R.guess); if (first < 0) first = classify(a, base(R.path), R.cat, -1);
        }
        if (z) d += "," + item("", z, c, DATA) + "]}";
        string k; for (int t = 0; t < 3; t++) if (cats[i][t]) k += (k.empty() ? "\"" : ",\"") + string(CATS[t]) + "\":" + std::to_string(cats[i][t]);
        out.push_back({tot, "{\"u\":" + std::to_string(i) + ",\"q\":" + std::to_string(a.kind == "left" && first >= 0 ? first : appSig(a)) + ",\"x\":" + std::to_string(main >= 0 ? main : go) + ",\"n\":" + quote(a.name) +
            ",\"v\":" + quote(a.version) + ",\"p\":" + quote(a.publisher) + ",\"t\":\"" + a.kind + "\",\"r\":" + std::to_string(cats[i][INSTALL]) + ",\"s\":" + std::to_string(tot) + ",\"k\":{" + k + "},\"d\":[" + d + "],\"i\":\"\",\"w\":\"\"}"});
    }
    std::sort(out.begin(), out.end(), [](const std::pair<ll, string> &p, const std::pair<ll, string> &q) { return p.first > q.first; });
    char when[32]; time_t now = time(nullptr); tm lt; localtime_r(&now, &lt); strftime(when, sizeof when, "%d-%m-%Y %H:%M", &lt);
    char secs[32]; snprintf(secs, sizeof secs, "%.1f", std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count());
    { std::lock_guard<std::mutex> g(mu); s.gen = ++gen; }
    string j = "{\"os\":\"mac\",\"full\":" + string(!pf.fullAccess || pf.fullAccess() ? "true" : "false") + ",\"gen\":" + std::to_string(s.gen) + ",\"secs\":" + secs + ",\"when\":" + quote(when) + ",\"files\":" + std::to_string(files) + ",\"denied\":" + std::to_string(s.denied) + ",\"apps\":[";
    for (size_t i = 0; i < out.size(); i++) j += (i ? "," : "") + out[i].second;
    j += "],\"sig\":["; for (size_t i = 0; i < s.sigs.size(); i++) j += (i ? ",[" : "[") + std::to_string(s.sigs[i].first) + "," + quote(s.sigs[i].second) + "]";
    s.json = j + "]}"; for (auto &r : s.roots) r.node.reset(); s.links.clear();
    return sp;
}

// ------------------------------------------------------------------ cleaning (only green folders, only on request)
static void sweepIn(int fd, const string &path, bool dry, ll dev, Engine::Swept &st, const Scan *s, std::atomic<ll> *live) {
    int copy = dup(fd); DIR *d = copy < 0 ? nullptr : fdopendir(copy); if (!d) { if (copy >= 0) close(copy); st.skipped++; return; }
    vector<string> names; while (dirent *e = readdir(d)) if (strcmp(e->d_name, ".") && strcmp(e->d_name, "..")) names.push_back(e->d_name);
    closedir(d);
    for (auto &n : names) {
        struct stat x; if (fstatat(fd, n.c_str(), &x, AT_SYMLINK_NOFOLLOW)) { if (errno != ENOENT) st.skipped++; continue; }
        if ((ll)x.st_dev != dev) continue;
        if (S_ISDIR(x.st_mode)) {
            string p = path + "/" + n; if (s && s->has(p)) continue;
            int k = openat(fd, n.c_str(), O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC); if (k < 0) { st.skipped++; continue; }
            struct stat y; if (!fstat(k, &y) && y.st_ino == x.st_ino && y.st_dev == x.st_dev) sweepIn(k, p, dry, dev, st, s, live);
            close(k); if (!dry) unlinkat(fd, n.c_str(), AT_REMOVEDIR);                 // stays if something was kept
        } else if (S_ISREG(x.st_mode)) {                                             // links, sockets and the like are never touched
            if (!dry && unlinkat(fd, n.c_str(), 0)) { if (errno != ENOENT) st.skipped++; continue; }
            ll z = x.st_nlink > 1 ? 0 : (ll)x.st_blocks * 512; st.bytes += z; st.files++; if (live) *live += z;
        }
    }
}
// Walks down from the home folder one step at a time without ever following a link, so the files really are where the path says.
void Engine::sweep(const string &path, bool dry, Swept &st, const Scan *s, std::atomic<ll> *lv) const {
    if (!allowed(path)) { st.skipped++; return; }
    int fd = open(pf.home.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC); struct stat h; if (fd < 0 || fstat(fd, &h)) { if (fd >= 0) close(fd); st.skipped++; return; }
    for (auto &c : split(path.substr(pf.home.size() + 1), '/')) {
        int k = openat(fd, c.c_str(), O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC); close(fd); fd = k; if (fd < 0) { st.skipped++; return; }
    }
    struct stat x; if (!fstat(fd, &x) && x.st_dev == h.st_dev) sweepIn(fd, path, dry, (ll)x.st_dev, st, s, lv); else st.skipped++;
    close(fd);
}
ll Engine::freeSpace() const { struct statvfs v; return statvfs(pf.home.c_str(), &v) ? 0 : (ll)v.f_bavail * (ll)v.f_frsize; }

vector<std::pair<int, vector<Proc>>> Engine::running(const Scan &s) const {
    std::map<int, vector<Proc>> r;
    for (auto &p : pf.programs()) for (string d = lower(p.path); d.size() > 1; d = dir(d)) {
        auto f = s.owned.find(d); if (f == s.owned.end()) continue;
        if (f->second >= 0) r[s.roots[f->second].app].push_back(p);
        break;
    }
    return {r.begin(), r.end()};
}
static string runJson(const vector<Proc> &l) {
    std::set<string> n; bool w = false; for (auto &p : l) { if (n.size() < 4) n.insert(base(p.path)); w |= p.window; }
    string j; for (auto &x : n) j += (j.empty() ? "" : ",") + quote(x);
    return "{\"exe\":[" + j + "],\"win\":" + (w ? "true}" : "false}");
}

void Engine::clean(vector<int> want, std::shared_ptr<Scan> s) {
    try {
        std::set<int> open; for (auto &r : running(*s)) open.insert(r.first);
        { std::lock_guard<std::mutex> g(mu); items.clear(); before = freeSpace(); after = 0; live = 0;
          for (int a : want) if (a >= 0 && a < (int)s->apps.size() && std::any_of(s->greens.begin(), s->greens.end(), [&](const std::pair<int, string> &x) { return s->roots[x.first].app == a; })) items.push_back({a, s->apps[a].name, {}, open.count(a) > 0}); }
        for (size_t i = 0; i < items.size(); i++) if (!items[i].run) for (auto &g : s->greens) if (s->roots[g.first].app == items[i].app) {
            Swept st; sweep(g.second, false, st, s.get(), &live);
            std::lock_guard<std::mutex> l(mu); items[i].st.bytes += st.bytes; items[i].st.files += st.files; items[i].st.skipped += st.skipped;
        }
        { std::lock_guard<std::mutex> g(mu); after = freeSpace(); state = "rescan"; }
        auto n = measure(); std::lock_guard<std::mutex> g(mu); cur = n; state = "done";
    } catch (...) { std::lock_guard<std::mutex> g(mu); state = "error"; }
}
void Engine::first() { std::shared_ptr<Scan> n; try { n = measure(); } catch (...) {} std::lock_guard<std::mutex> g(mu); if (n) cur = n; state = n ? "idle" : "error"; }
bool Engine::busyDeleting() { std::lock_guard<std::mutex> g(mu); return state == "run"; }
string Engine::progress() {
    string j; std::lock_guard<std::mutex> g(mu);
    for (auto &i : items) j += (j.empty() ? "" : ",") + ("{\"n\":" + quote(i.name)) + ",\"z\":" + std::to_string(i.st.bytes) + ",\"c\":" + std::to_string(i.st.files) + ",\"s\":" + std::to_string(i.st.skipped) + ",\"run\":" + (i.run ? "true}" : "false}");
    return "{\"state\":\"" + state + "\",\"z\":" + std::to_string(live) + ",\"items\":[" + j + "],\"files\":" + std::to_string(files) + ",\"before\":" + std::to_string(before) + ",\"after\":" + std::to_string(after) + "}";
}

static bool number(const string &s, ll &n) { if (s.empty() || s.size() > 9 || !std::all_of(s.begin(), s.end(), [](unsigned char c) { return isdigit(c); })) return false; n = atoll(s.c_str()); return true; }
Answer Engine::handle(const string &verb, const string &path, const string &g) {
    std::shared_ptr<Scan> s; string st; { std::lock_guard<std::mutex> l(mu); s = cur; st = state; }
    size_t c = path.find('/'); string what = path.substr(0, c), arg = c == string::npos ? "" : path.substr(c + 1);
    bool get = verb == "GET", post = verb == "POST"; ll n = 0;
    if (get && path == "progress") return {200, progress()};
    if (post && path == "access") { if (pf.askAccess) pf.askAccess(); return {204, ""}; }
    if (!s) return {409, ""};
    bool same = g == std::to_string(s->gen);                          // numbers from an older scan mean something else now
    if (get && path == "data") return {200, s->json};
    if (get && path == "running") { string j; for (auto &r : running(*s)) j += (j.empty() ? "\"" : ",\"") + std::to_string(r.first) + "\":" + runJson(r.second); return {200, "{" + j + "}"}; }
    if (get && path == "plan") {
        if (st == "refresh") return {409, ""};
        std::map<int, Swept> t; for (auto &x : s->greens) sweep(x.second, true, t[s->roots[x.first].app], s.get(), nullptr);
        std::map<int, string> run; for (auto &r : running(*s)) run[r.first] = runJson(r.second);
        vector<std::pair<ll, string>> l;
        for (auto &x : t) if (x.second.bytes >= 1 << 20) l.push_back({x.second.bytes, "{\"u\":" + std::to_string(x.first) + ",\"n\":" + quote(s->apps[x.first].name) + ",\"z\":" + std::to_string(x.second.bytes) + ",\"c\":" + std::to_string(x.second.files) + ",\"run\":" + (run.count(x.first) ? run[x.first] : "null") + "}"});
        std::sort(l.begin(), l.end(), [](const std::pair<ll, string> &p, const std::pair<ll, string> &q) { return p.first > q.first; });
        string j; for (auto &x : l) j += (j.empty() ? "" : ",") + x.second;
        return {200, "{\"items\":[" + j + "],\"free\":" + std::to_string(freeSpace()) + "}"};
    }
    if (!post) return {};
    if (path == "refresh" || what == "clean") {
        vector<int> want; if (what == "clean") for (auto &x : split(arg, ',')) { if (!number(x, n)) return {}; want.push_back((int)n); }
        { std::lock_guard<std::mutex> l(mu); if (state == "run" || state == "rescan" || state == "refresh" || state == "scan" || (what == "clean" && (g != std::to_string(cur->gen)))) return {409, ""};
          state = what == "clean" ? "run" : "refresh"; items.clear(); live = 0; files = 0; }
        if (what == "clean") std::thread(&Engine::clean, this, want, s).detach();
        else std::thread([this] { std::shared_ptr<Scan> k; try { k = measure(); } catch (...) {} std::lock_guard<std::mutex> l(mu); if (k) cur = k; state = k ? "done" : "error"; }).detach();
        return {204, ""};
    }
    if (!number(arg, n)) return {};
    if (!same) return {409, ""};
    if (what == "open") {
        if (n >= (ll)s->open.size()) return {};
        struct stat x; if (lstat(s->open[n].first.c_str(), &x)) return {410, ""};
        pf.show(s->open[n].first, s->open[n].second); return {204, ""};
    }
    if (what == "close" || what == "kill") {
        auto mine = [&] { vector<Proc> l; for (auto &r : running(*s)) if (r.first == n) l = r.second; return l; };
        auto l = mine(); for (auto &p : l) if (what == "kill" || p.window) pf.stop(p.pid, what == "kill");
        bool gone = l.empty(); for (int i = 0; i < 12 && !gone; i++) { usleep(500000); gone = mine().empty(); }
        return {200, gone ? "{\"closed\":true}" : "{\"closed\":false}"};
    }
    return {};
}
