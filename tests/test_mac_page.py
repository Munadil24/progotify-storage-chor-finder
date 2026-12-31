"""Opens the report page of the finished Mac app in WebKit and checks that the lists in its dialogs can be seen. macOS only.

    python3 tests/test_mac_page.py "build/disk/Progotify Storage Chor Finder.app"
"""
import json, os, pathlib, subprocess, sys, tempfile
page = (pathlib.Path(sys.argv[1]) / "Contents/Resources/report.html").read_text(encoding="utf-8")
data = {"os": "mac", "full": True, "gen": 1, "secs": 1, "when": "01-01-2027 10:00", "files": 1, "denied": 0, "sig": [[1, "x"]],
        "apps": [{"u": 0, "q": 0, "x": 0, "n": "Demo", "v": "", "p": "", "t": "app", "r": 1 << 20, "s": 1 << 20, "k": {"install": 1 << 20}, "d": [], "i": "", "w": ""}]}
JS = """const r=[];for(const n of[3,80]){dlg('t',[el('p','','text'),...Array.from({length:n},()=>{const l=el('label','it');l.append(el('input'),el('span','','a'),el('b','','1 MB'));return l})],[['x','no',shut]]);
const h=s=>document.querySelector(s).getBoundingClientRect(),b=h('#db');r.push([n,b.height,h('#db .it').bottom<=b.bottom,h('#da').bottom<=innerHeight])}return JSON.stringify(r)"""
CODE = """#import <Cocoa/Cocoa.h>
#import <WebKit/WebKit.h>
@interface D : NSObject <WKNavigationDelegate> @end
@implementation D
- (void)webView:(WKWebView *)w didFinishNavigation:(WKNavigation *)n { [w callAsyncJavaScript:@(getenv("JS")) arguments:nil inFrame:nil inContentWorld:WKContentWorld.pageWorld completionHandler:^(id r, NSError *e) { puts([[NSString stringWithFormat:@"%@", r ?: e] UTF8String]); exit(e != nil); }]; }
@end
int main(int c, char **v) { @autoreleasepool { [NSApplication sharedApplication]; D *d = [D new]; WKWebView *w = [[WKWebView alloc] initWithFrame:NSMakeRect(0, 0, 1200, 800)]; w.navigationDelegate = d;
    NSURL *u = [NSURL fileURLWithPath:@(v[1])]; [w loadFileURL:u allowingReadAccessToURL:u]; [NSApp run]; } }
"""
with tempfile.TemporaryDirectory() as t:
    pathlib.Path(t, "p.html").write_text(page.replace("/*DATA*/null", json.dumps(data)), encoding="utf-8"); pathlib.Path(t, "p.m").write_text(CODE)
    subprocess.run(["clang", "-fobjc-arc", t + "/p.m", "-framework", "Cocoa", "-framework", "WebKit", "-o", t + "/p"], check=True)
    out = subprocess.run([t + "/p", t + "/p.html"], env={**os.environ, "JS": JS}, capture_output=True, text=True, timeout=60).stdout.strip()
print("dialogs [rows, list height, first row visible, buttons visible]:", out)
assert all(h > 100 and row and buttons for _, h, row, buttons in json.loads(out)), "a list in a dialog cannot be seen"
