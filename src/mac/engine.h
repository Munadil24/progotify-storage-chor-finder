// The part of the Mac version that finds, measures and cleans. Plain C++ and POSIX: everything that needs macOS itself
// (list of apps, open programs, Finder) comes in through Platform, so the rules can be tested anywhere.
#pragma once
#include <atomic>
#include <functional>
#include <memory>
#include <mutex>
#include <string>
#include <vector>

struct AppInfo { std::string name, id, path, version, publisher; std::vector<std::string> groups, programs; bool system = false; };
struct Proc { int pid; std::string path; bool window; std::string cwd; };       // cwd: the folder it works in
struct Platform {
    std::string home, library = "/Library";
    std::vector<std::string> appFolders{"/Applications"}, brew{"/opt/homebrew", "/usr/local/Homebrew", "/usr/local/Cellar", "/usr/local/Caskroom"}, own;
    std::function<std::vector<AppInfo>()> apps;
    std::function<std::vector<Proc>()> programs;
    std::function<void(int pid, bool force)> stop;
    std::function<void(const std::string &path, bool file)> show;      // in Finder
    std::function<bool()> fullAccess;                                 // Full Disk Access
    std::function<void()> askAccess;
};
struct Answer { int status = 404; std::string body; };

struct Scan;
class Engine {
public:
    explicit Engine(Platform p);
    void first();                                                     // first measurement; blocks
    Answer handle(const std::string &verb, const std::string &path, const std::string &gen);
    bool busyDeleting();
    // the rules that decide what may ever be deleted; public for the tests
    bool allowed(const std::string &path) const;
    struct Swept { long long bytes = 0, files = 0, skipped = 0; };
    void sweep(const std::string &path, bool dry, Swept &st, const Scan *s, std::atomic<long long> *live) const;
    // the same for developers: folders inside a project that its tools make again.  kind: pkg, venv or build
    bool junk(const std::string &path, std::string &kind) const;
    void discard(const std::string &path, bool dry, Swept &st, std::atomic<long long> *live) const;
private:
    struct Item { int app; std::string name; Swept st; bool run; };
    struct Dev { std::string path, kind; long long newest; Swept st; };
    Platform pf; mutable std::mutex mu;
    std::shared_ptr<Scan> cur; int gen = 0;
    std::string state = "scan"; std::vector<Item> items; long long before = 0, after = 0;
    std::atomic<long long> files{0}, live{0};
    std::shared_ptr<Scan> measure(); std::string disk(const Scan *s) const;
    void clean(std::vector<int> want, std::shared_ptr<Scan> s);
    std::shared_ptr<std::vector<Dev>> dev; int devGen = 0;
    void findDev(); void cleanDev(std::vector<int> want, std::shared_ptr<std::vector<Dev>> l);
    std::string shortPath(const std::string &path) const;
    std::string progress(); long long freeSpace() const;
    std::vector<std::pair<int, std::vector<Proc>>> running(const Scan &s) const;
};
