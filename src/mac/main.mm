// Progotify Storage Chor Finder for macOS: the window, and what the engine needs from the system.
//
//    Progotify Storage Chor Finder.app/Contents/MacOS/StorageChorFinder            opens the window
//    ... --widget                                                                   starts in the menu bar only, with the widget open
//    ... --stdio                                                                    answers requests from standard input (used by the tests)
#import <Cocoa/Cocoa.h>
#import <Security/Security.h>
#import <ServiceManagement/ServiceManagement.h>
#import <WebKit/WebKit.h>
#include <fcntl.h>
#include <iostream>
#include <libproc.h>
#include <signal.h>
#include "engine.h"

static std::string str(NSString *s) { return s.length ? std::string(s.UTF8String ?: "") : std::string(); }
static NSString *ns(const std::string &s) { return [[NSFileManager defaultManager] stringWithFileSystemRepresentation:s.c_str() length:s.size()]; }

static void findApps(NSString *folder, int depth, std::vector<AppInfo> &out) {
    NSFileManager *fm = NSFileManager.defaultManager;
    for (NSString *n in [[fm contentsOfDirectoryAtPath:folder error:nil] sortedArrayUsingSelector:@selector(compare:)]) @autoreleasepool {
        if ([n hasPrefix:@"."]) continue;
        NSString *p = [folder stringByAppendingPathComponent:n]; NSDictionary *at = [fm attributesOfItemAtPath:p error:nil];
        if (![at.fileType isEqual:NSFileTypeDirectory]) continue;                                  // also leaves out links
        if (![n.pathExtension.lowercaseString isEqual:@"app"]) { if (depth < 3) findApps(p, depth + 1, out); continue; }
        NSDictionary *i = [NSDictionary dictionaryWithContentsOfFile:[p stringByAppendingPathComponent:@"Contents/Info.plist"]];
        auto text = [&](NSString *k) { id v = i[k]; return [v isKindOfClass:NSString.class] ? str(v) : std::string(); };
        AppInfo a; a.path = p.fileSystemRepresentation; a.name = str(n.stringByDeletingPathExtension); a.id = text(@"CFBundleIdentifier"); a.version = text(@"CFBundleShortVersionString");
        for (NSString *k in @[@"CFBundleExecutable", @"CFBundleName", @"CFBundleDisplayName"]) { std::string v = text(k); if (!v.empty()) a.programs.push_back(v); }
        a.system = a.id == "com.apple.Safari";
        SecStaticCodeRef code = nullptr; CFDictionaryRef info = nullptr;                          // shared folders this app has signed up for
        if (SecStaticCodeCreateWithPath((__bridge CFURLRef)[NSURL fileURLWithPath:p], kSecCSDefaultFlags, &code) == errSecSuccess) {
            if (SecCodeCopySigningInformation(code, kSecCSSigningInformation, &info) == errSecSuccess && info) {
                NSDictionary *e = ((__bridge NSDictionary *)info)[(__bridge NSString *)kSecCodeInfoEntitlementsDict];
                id g = [e isKindOfClass:NSDictionary.class] ? e[@"com.apple.security.application-groups"] : nil;
                if ([g isKindOfClass:NSArray.class]) for (id x in g) if ([x isKindOfClass:NSString.class]) a.groups.push_back(str(x));
            }
            if (info) CFRelease(info);
            CFRelease(code);
        }
        out.push_back(a);
    }
}

static std::vector<Proc> programs() {                                                             // of this person only
    std::vector<Proc> r; int n = proc_listallpids(nullptr, 0); if (n <= 0) return r;
    std::vector<pid_t> ids(n + 200); n = proc_listallpids(ids.data(), (int)(ids.size() * sizeof(pid_t)));
    for (int i = 0; i < n && i < (int)ids.size(); i++) @autoreleasepool {
        struct proc_bsdinfo b; char p[PROC_PIDPATHINFO_MAXSIZE];
        if (ids[i] <= 0 || ids[i] == getpid() || proc_pidinfo(ids[i], PROC_PIDTBSDINFO, 0, &b, sizeof b) != (int)sizeof b || b.pbi_uid != getuid() || proc_pidpath(ids[i], p, sizeof p) <= 0) continue;
        NSRunningApplication *a = [NSRunningApplication runningApplicationWithProcessIdentifier:ids[i]];
        struct proc_vnodepathinfo v; bool in = proc_pidinfo(ids[i], PROC_PIDVNODEPATHINFO, 0, &v, sizeof v) == (int)sizeof v;
        r.push_back({ids[i], p, a && a.activationPolicy == NSApplicationActivationPolicyRegular, in ? v.pvi_cdir.vip_path : ""});
    }
    return r;
}

static Platform platform() {
    Platform p; p.home = NSHomeDirectory().fileSystemRepresentation;
    p.appFolders = {"/Applications", p.home + "/Applications"};
    std::string me = str(NSBundle.mainBundle.bundleIdentifier); p.own = {NSBundle.mainBundle.bundlePath.fileSystemRepresentation};
    for (auto d : {"Caches", "WebKit", "HTTPStorages"}) p.own.push_back(p.home + "/Library/" + d + "/" + me);
    p.own.push_back(p.home + "/Library/Saved Application State/" + me + ".savedState");
    p.apps = [f = p.appFolders] { std::vector<AppInfo> r; for (auto &x : f) @autoreleasepool { findApps(ns(x), 0, r); } 
        std::string me = NSBundle.mainBundle.bundlePath.fileSystemRepresentation, id = str(NSBundle.mainBundle.bundleIdentifier); std::vector<AppInfo> k; for (auto &a : r) if (a.path != me && a.id != id) k.push_back(a); return k; };
    p.programs = programs;
    p.stop = [](int pid, bool force) { @autoreleasepool { if (force) kill(pid, SIGKILL); else [[NSRunningApplication runningApplicationWithProcessIdentifier:pid] terminate]; } };
    p.show = [](const std::string &path, bool file) { dispatch_async(dispatch_get_main_queue(), ^{
        NSWorkspace *w = NSWorkspace.sharedWorkspace; NSString *s = ns(path);                      // an app is shown, never started
        if (file || [w isFilePackageAtPath:s] || [s.pathExtension.lowercaseString isEqual:@"app"]) [w activateFileViewerSelectingURLs:@[[NSURL fileURLWithPath:s]]]; else [w selectFile:nil inFileViewerRootedAtPath:s]; }); };
    p.fullAccess = [] { int f = open("/Library/Application Support/com.apple.TCC/TCC.db", O_RDONLY); if (f >= 0) close(f); return f >= 0; };
    p.askAccess = [] { dispatch_async(dispatch_get_main_queue(), ^{ [NSWorkspace.sharedWorkspace openURL:[NSURL URLWithString:@"x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles"]]; }); };
    return p;
}

static Engine *engine;
static std::string resource(NSString *name) { NSData *d = [NSData dataWithContentsOfURL:[NSBundle.mainBundle URLForResource:name withExtension:@"html"]]; return std::string((const char *)d.bytes, d.length); }
static void ui(const std::string &path);                                                          // what the widget asks of the app itself
static Answer login() { return {200, SMAppService.mainAppService.status == SMAppServiceStatusEnabled ? "{\"on\":true}" : "{\"on\":false}"}; }
static Answer answer(const std::string &verb, const std::string &path, const std::string &gen) {
    if (verb == "GET" && path == "widget") return {200, resource(@"widget")};
    if (verb == "GET" && path == "login") return login();
    if (verb == "POST" && (path == "login/on" || path == "login/off")) { SMAppService *s = SMAppService.mainAppService; if (path == "login/on") [s registerAndReturnError:nil]; else [s unregisterAndReturnError:nil]; return login(); }
    if (verb == "POST" && (path == "window" || path == "window/dev" || path == "quit")) { dispatch_async(dispatch_get_main_queue(), ^{ ui(path); }); return {204, ""}; }
    if (verb != "GET" || !path.empty()) return engine->handle(verb, path, gen);
    Answer d = engine->handle("GET", "data", ""); if (d.status != 200) return {200, resource(@"loading")};
    std::string h = resource(@"report"), mark = "/*DATA*/null"; size_t i = h.find(mark); if (i != std::string::npos) h.replace(i, mark.size(), d.body);
    return {200, h};
}

// The page talks to the engine through its own address, chor://app/, which only this window knows. No network port is opened.
@interface Chor : NSObject <NSApplicationDelegate, WKURLSchemeHandler, WKNavigationDelegate, WKUIDelegate, NSWindowDelegate, NSPopoverDelegate>
@property NSWindow *window; @property WKWebView *web; @property NSStatusItem *item; @property NSPopover *widget; @property WKWebView *small; @property BOOL started, wantsDev; @property NSTimeInterval closed; @property NSHashTable *live;
@end
@implementation Chor
- (void)applicationDidFinishLaunching:(NSNotification *)n {
    NSString *title = @"Progotify স্টোরেজ চোর Finder"; self.live = [NSHashTable weakObjectsHashTable];
    NSMenu *bar = [NSMenu new]; auto menu = [&](NSString *t) { NSMenuItem *i = [bar addItemWithTitle:t action:nil keyEquivalent:@""]; return i.submenu = [[NSMenu alloc] initWithTitle:t]; };
    NSMenu *m = menu(title); [m addItemWithTitle:@"লুকান" action:@selector(hide:) keyEquivalent:@"h"]; [m addItem:NSMenuItem.separatorItem]; [m addItemWithTitle:@"বন্ধ করুন" action:@selector(terminate:) keyEquivalent:@"q"];
    m = menu(@"Edit"); [m addItemWithTitle:@"Cut" action:@selector(cut:) keyEquivalent:@"x"]; [m addItemWithTitle:@"Copy" action:@selector(copy:) keyEquivalent:@"c"]; [m addItemWithTitle:@"Paste" action:@selector(paste:) keyEquivalent:@"v"]; [m addItemWithTitle:@"Select All" action:@selector(selectAll:) keyEquivalent:@"a"];
    m = menu(@"Window"); [m addItemWithTitle:@"Minimize" action:@selector(performMiniaturize:) keyEquivalent:@"m"]; [m addItemWithTitle:@"Close" action:@selector(performClose:) keyEquivalent:@"w"]; [m addItemWithTitle:@"Full Screen" action:@selector(toggleFullScreen:) keyEquivalent:@"f"].keyEquivalentModifierMask = NSEventModifierFlagCommand | NSEventModifierFlagControl;
    NSApp.mainMenu = bar;
    self.item = [NSStatusBar.systemStatusBar statusItemWithLength:NSSquareStatusItemLength]; NSStatusBarButton *b = self.item.button;
    b.image = [NSImage imageWithSystemSymbolName:@"internaldrive" accessibilityDescription:title]; b.toolTip = title; b.target = self; b.action = @selector(toggleWidget);
    NSAppleEventDescriptor *e = NSAppleEventManager.sharedAppleEventManager.currentAppleEvent;      // started by the Mac at login: stay quietly in the menu bar
    BOOL atLogin = e.eventID == kAEOpenApplication && [e paramDescriptorForKeyword:keyAEPropData].enumCodeValue == keyAELaunchedAsLogInItem;
    if ([NSProcessInfo.processInfo.arguments containsObject:@"--widget"]) dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC), dispatch_get_main_queue(), ^{ [self toggleWidget]; });
    else if (!atLogin) [self openWindow];
}
- (void)scan {                                                                                    // the first time something is opened, never by itself
    if (self.started) return;
    self.started = YES; dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{ engine->first(); });
}
- (WKWebView *)page:(NSString *)url frame:(NSRect)r {
    WKWebViewConfiguration *c = [WKWebViewConfiguration new]; c.websiteDataStore = WKWebsiteDataStore.nonPersistentDataStore; [c setURLSchemeHandler:self forURLScheme:@"chor"];
    WKWebView *w = [[WKWebView alloc] initWithFrame:r configuration:c]; w.autoresizingMask = NSViewWidthSizable | NSViewHeightSizable;
    w.navigationDelegate = self; w.UIDelegate = self; [w setValue:@NO forKey:@"drawsBackground"];
    [w loadRequest:[NSURLRequest requestWithURL:[NSURL URLWithString:url]]]; return w;
}
- (void)toggleWidget {
    if (self.widget.shown) { [self.widget close]; return; }
    if (NSProcessInfo.processInfo.systemUptime - self.closed < .4) return;                        // this very click on the icon has just closed it
    [self scan];
    if (!self.widget) {
        CGFloat tall = MIN(650, NSScreen.mainScreen.visibleFrame.size.height - 40); NSViewController *v = [NSViewController new]; self.small = [self page:@"chor://app/widget" frame:NSMakeRect(0, 0, 340, tall)]; v.view = self.small;
        self.widget = [NSPopover new]; self.widget.contentViewController = v; self.widget.contentSize = NSMakeSize(340, tall); self.widget.behavior = NSPopoverBehaviorTransient; self.widget.animates = NO; self.widget.delegate = self; self.widget.appearance = [NSAppearance appearanceNamed:NSAppearanceNameDarkAqua];
    } else [self.small evaluateJavaScript:@"show()" completionHandler:nil];
    [NSApp activateIgnoringOtherApps:YES]; [self.widget showRelativeToRect:self.item.button.bounds ofView:self.item.button preferredEdge:NSRectEdgeMinY]; [self.small.window makeKeyWindow];
}
- (void)popoverDidClose:(NSNotification *)n { self.closed = NSProcessInfo.processInfo.systemUptime; }
- (void)openWindow {
    [self scan]; NSApp.activationPolicy = NSApplicationActivationPolicyRegular;
    if (self.window) { [self.window makeKeyAndOrderFront:nil]; [NSApp activateIgnoringOtherApps:YES]; return; }
    NSString *title = @"Progotify স্টোরেজ চোর Finder";
    NSRect s = NSScreen.mainScreen.visibleFrame; NSSize z = NSMakeSize(MIN(1360, s.size.width * .92), MIN(900, s.size.height * .94));
    self.window = [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, z.width, z.height) styleMask:NSWindowStyleMaskTitled | NSWindowStyleMaskClosable | NSWindowStyleMaskMiniaturizable | NSWindowStyleMaskResizable backing:NSBackingStoreBuffered defer:NO];
    self.window.title = title; self.window.minSize = NSMakeSize(420, 480); self.window.releasedWhenClosed = NO; self.window.titlebarAppearsTransparent = YES;
    self.window.appearance = [NSAppearance appearanceNamed:NSAppearanceNameDarkAqua]; self.window.backgroundColor = [NSColor colorWithSRGBRed:8 / 255. green:11 / 255. blue:7 / 255. alpha:1];
    self.window.delegate = self; self.web = [self page:@"chor://app/" frame:self.window.contentView.bounds];
    [self.window.contentView addSubview:self.web]; [self.window center]; [self.window makeKeyAndOrderFront:nil]; [NSApp activateIgnoringOtherApps:YES];
}
- (void)windowWillClose:(NSNotification *)n { NSApp.activationPolicy = NSApplicationActivationPolicyAccessory; }      // stays in the menu bar, leaves the Dock
- (void)windowDidBecomeKey:(NSNotification *)n { [self.web evaluateJavaScript:@"typeof sync=='function'&&sync(),0" completionHandler:nil]; }     // the widget may have cleaned meanwhile
- (BOOL)applicationShouldHandleReopen:(NSApplication *)a hasVisibleWindows:(BOOL)v { [self openWindow]; return NO; }
- (void)developer { self.wantsDev = YES; [self openWindow]; [self startDev]; }
- (void)startDev {                                                                                // once the report is there
    if (!self.wantsDev) return;
    [self.web evaluateJavaScript:@"typeof devs=='function'&&!scan&&!$('dlg').open?(devs(),1):0" completionHandler:^(id r, NSError *e) { if ([r isKindOfClass:NSNumber.class] && [r intValue]) self.wantsDev = NO; }];
}
- (void)webView:(WKWebView *)w didFinishNavigation:(WKNavigation *)n { if (w == self.web) [self startDev]; }
- (void)webView:(WKWebView *)w startURLSchemeTask:(id<WKURLSchemeTask>)t {
    [self.live addObject:t]; NSURLRequest *q = t.request;
    std::string verb = str(q.HTTPMethod), path = str([q.URL.path stringByTrimmingCharactersInSet:[NSCharacterSet characterSetWithCharactersInString:@"/"]]), gen = str([q valueForHTTPHeaderField:@"X-Scan"]);
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        Answer a = answer(verb, path, gen); NSData *d = [NSData dataWithBytes:a.body.data() length:a.body.size()];
        dispatch_async(dispatch_get_main_queue(), ^{
            if (![self.live containsObject:t]) return;
            [t didReceiveResponse:[[NSHTTPURLResponse alloc] initWithURL:q.URL statusCode:a.status HTTPVersion:@"HTTP/1.1" headerFields:@{@"Content-Type": path.empty() || path == "widget" ? @"text/html; charset=utf-8" : @"application/json; charset=utf-8", @"Cache-Control": @"no-store", @"Content-Length": @(d.length).stringValue}]];
            [t didReceiveData:d]; [t didFinish]; [self.live removeObject:t];
        });
    });
}
- (void)webView:(WKWebView *)w stopURLSchemeTask:(id<WKURLSchemeTask>)t { [self.live removeObject:t]; }
- (void)webView:(WKWebView *)w decidePolicyForNavigationAction:(WKNavigationAction *)a decisionHandler:(void (^)(WKNavigationActionPolicy))ok { ok([a.request.URL.scheme isEqual:@"chor"] ? WKNavigationActionPolicyAllow : WKNavigationActionPolicyCancel); if (![a.request.URL.scheme isEqual:@"chor"]) [self away:a.request.URL]; }
- (WKWebView *)webView:(WKWebView *)w createWebViewWithConfiguration:(WKWebViewConfiguration *)c forNavigationAction:(WKNavigationAction *)a windowFeatures:(WKWindowFeatures *)f { [self away:a.request.URL]; return nil; }
- (void)away:(NSURL *)u { if ([u.scheme isEqual:@"https"]) [NSWorkspace.sharedWorkspace openURL:u]; }
- (void)webViewWebContentProcessDidTerminate:(WKWebView *)w { [w reload]; }
- (BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication *)a { return NO; }
- (BOOL)applicationSupportsSecureRestorableState:(NSApplication *)a { return YES; }
- (NSApplicationTerminateReply)applicationShouldTerminate:(NSApplication *)a {                     // lets a running clean-up finish first
    if (!engine->busyDeleting()) return NSTerminateNow;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{ while (engine->busyDeleting()) usleep(200000); dispatch_async(dispatch_get_main_queue(), ^{ [NSApp replyToApplicationShouldTerminate:YES]; }); });
    return NSTerminateLater;
}
@end
static void ui(const std::string &path) {
    if (path == "quit") { [NSApp terminate:nil]; return; }
    Chor *d = (Chor *)NSApp.delegate; [d.widget close]; if (path == "window/dev") [d developer]; else [d openWindow];
}

int main(int argc, const char **argv) {
    @autoreleasepool {
        engine = new Engine(platform());
        if (argc > 1 && !strcmp(argv[1], "--stdio")) {
            engine->first(); std::cout << "ready" << std::endl; std::string verb, path, gen;
            while (std::cin >> verb >> path >> gen) { Answer a = answer(verb, path == "-" ? "" : path, gen); std::cout << a.status << " " << a.body.size() << "\n" << a.body << std::endl; }
            _exit(0);
        }
        NSApplication *app = NSApplication.sharedApplication; Chor *d = [Chor new]; app.delegate = d; app.activationPolicy = NSApplicationActivationPolicyAccessory; [app run];
    }
    return 0;
}
