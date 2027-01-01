/* Progotify Storage Chor Finder - launcher. Runs the script stored in this file with the Python bundled in it. */
#include <windows.h>
#include <shellapi.h>
#include <shlobj.h>
#include <sddl.h>
#include <stdio.h>
#include <wchar.h>
#include <stdlib.h>
#include "LzmaDec.h"
static void *la(ISzAllocPtr p, size_t n) { return malloc(n); }
static void lf(ISzAllocPtr p, void *a) { free(a); }
static const ISzAlloc alloc = { la, lf };
static wchar_t self[1024], py[1200];
static HANDLE done;
static BOOL hidden_mode;                 /* --no-open: used by the tests, shows no window */
int show_window(const wchar_t *url, const wchar_t *dll, const wchar_t *data, HANDLE process, void (*ready)(void), int small_only);
int wait_in_tray(void);
static BOOL tray_mode;                   /* --tray: started together with Windows */
static wchar_t dir[600], view[600];
/* delete a folder of ours with everything in it; links are removed, never followed */
static BOOL wipe(const wchar_t *p) {
    wchar_t *f = malloc(2200 * sizeof *f); WIN32_FIND_DATAW d; HANDLE h; DWORD a = GetFileAttributesW(p);
    if (!f || a == INVALID_FILE_ATTRIBUTES || wcslen(p) > 1800) { free(f); return a == INVALID_FILE_ATTRIBUTES; }
    if (!(a & FILE_ATTRIBUTE_REPARSE_POINT)) {
        _snwprintf(f, 2200, L"%ls\\*", p);
        if ((h = FindFirstFileW(f, &d)) != INVALID_HANDLE_VALUE) {
            do {
                if (!wcscmp(d.cFileName, L".") || !wcscmp(d.cFileName, L"..")) continue;
                _snwprintf(f, 2200, L"%ls\\%ls", p, d.cFileName);
                if (d.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) wipe(f); else DeleteFileW(f);
            } while (FindNextFileW(h, &d));
            FindClose(h);
        }
    }
    free(f); return RemoveDirectoryW(p);
}
/* remove our own folders left behind when the PC was switched off; only our known file names, never through links */
static void stale(const wchar_t *base) {
    static const wchar_t *k[] = { L"python.exe", L"python312.dll", L"python312.zip", L"python312._pth", L"vcruntime140.dll", L"_ctypes.pyd",
                                  L"_socket.pyd", L"select.pyd", L"libffi-8.dll", L"WebView2Loader.dll", L"address.txt", L"LICENSE.txt", L"WebView2-LICENSE.txt" };
    wchar_t p[900]; WIN32_FIND_DATAW d; HANDLE h; int i;
    wchar_t t[400]; GetTempPathW(400, t);
    _snwprintf(p, 900, L"%lsProgotifyView-????????", t);                                 /* page data of an earlier run */
    if ((h = FindFirstFileW(p, &d)) != INVALID_HANDLE_VALUE) {
        do {
            _snwprintf(p, 900, L"%ls%ls\\EBWebView\\lockfile", t, d.cFileName);
            if (!DeleteFileW(p) && GetLastError() == ERROR_SHARING_VIOLATION) continue;     /* in use by another copy */
            _snwprintf(p, 900, L"%ls%ls", t, d.cFileName); wipe(p);
        } while (FindNextFileW(h, &d));
        FindClose(h);
    }
    _snwprintf(p, 900, L"%lsProgotify-????????????", base);
    if ((h = FindFirstFileW(p, &d)) == INVALID_HANDLE_VALUE) return;
    do {
        if (!(d.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) || d.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) continue;
        for (i = 0; i < 13; i++) {
            _snwprintf(p, 900, L"%ls%ls\\%ls", base, d.cFileName, k[i]);
            if (!DeleteFileW(p) && !i && GetLastError() != ERROR_FILE_NOT_FOUND) break;   /* still running: leave it alone */
        }
        if (i == 13) { _snwprintf(p, 900, L"%ls%ls", base, d.cFileName); RemoveDirectoryW(p); }
    } while (FindNextFileW(h, &d));
    FindClose(h);
}
/* unpack the bundled Python into a private temporary folder, removed again at the end */
static BOOL unpack(BOOL admin) {
    HRSRC r = FindResourceW(NULL, MAKEINTRESOURCEW(101), RT_RCDATA); BYTE *z, *b, *p; DWORD zn, n, k; SizeT raw, in; ELzmaStatus st; int t;
    wchar_t base[400], nm[64], f[700]; HANDLE h;
    if (!r) return FALSE;
    z = LockResource(LoadResource(NULL, r)); zn = SizeofResource(NULL, r); raw = *(DWORD *)(z + 5); in = zn - 13;
    b = malloc(raw); if (!b || LzmaDecode(b, &raw, z + 13, &in, z, 5, LZMA_FINISH_ANY, &st, &alloc) != SZ_OK) return FALSE;
    if (admin) { GetWindowsDirectoryW(base, 380); wcscat(base, L"\\Temp\\"); } else GetTempPathW(400, base);
    stale(base);
    /* with admin rights, only administrators may open the folder, so nobody can slip a file into it */
    SECURITY_ATTRIBUTES sa = { sizeof sa, NULL, FALSE };
    if (admin) ConvertStringSecurityDescriptorToSecurityDescriptorW(L"D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)", SDDL_REVISION_1, &sa.lpSecurityDescriptor, NULL);
    for (t = 0; t < 50; t++) {
        _snwprintf(dir, 600, L"%lsProgotify-%08lx%04x", base, GetTickCount() ^ (GetCurrentProcessId() << 12), t);
        if (CreateDirectoryW(dir, admin ? &sa : NULL)) break;          /* must be new, never reuse an existing folder */
    }
    if (t == 50) return FALSE;
    for (p = b; p < b + raw; p += n) {
        k = *(DWORD *)p; p += 4; nm[MultiByteToWideChar(CP_UTF8, 0, (char *)p, k, nm, 63)] = 0; p += k; n = *(DWORD *)p; p += 4;
        _snwprintf(f, 700, L"%ls\\%ls", dir, nm);
        h = CreateFileW(f, GENERIC_WRITE, 0, NULL, CREATE_NEW, 0, NULL);
        if (h == INVALID_HANDLE_VALUE || !WriteFile(h, p, n, &k, NULL) || k != n) return FALSE;
        CloseHandle(h);
    }
    GetTempPathW(400, base); _snwprintf(view, 600, L"%lsProgotifyView-%08lx", base, GetTickCount() ^ (GetCurrentProcessId() << 12));
    free(b); _snwprintf(py, 1200, L"\"%ls\\python.exe\"", dir); return TRUE;
}
static void cleanup(void) {
    int t;
    for (t = 0; dir[0] && t < 20 && !wipe(dir); t++) Sleep(100);
    for (t = 0; view[0] && t < 80 && !wipe(view); t++) Sleep(100);      /* the web view needs a moment to let go */
}
static void ready(void) { FreeConsole(); }                              /* our window is up: close the black one */
static int start(const wchar_t *cmd) {
    static wchar_t b[8192]; wchar_t f[700], url[300] = L"", args[320]; char u[300] = ""; DWORD n = 0, rc = 1; HANDLE h, w[2];
    STARTUPINFOW si = { sizeof si }; PROCESS_INFORMATION pi;
    wcsncpy(b, cmd, 8191);
    if (!CreateProcessW(NULL, b, NULL, NULL, TRUE, tray_mode ? CREATE_NO_WINDOW : 0, NULL, NULL, &si, &pi)) return 1;
    w[0] = pi.hProcess; w[1] = done;
    if (WaitForMultipleObjects(2, w, FALSE, INFINITE) == WAIT_OBJECT_0 + 1) {
        _snwprintf(f, 700, L"%ls\\address.txt", dir);
        if ((h = CreateFileW(f, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL)) != INVALID_HANDLE_VALUE) { ReadFile(h, u, 299, &n, NULL); CloseHandle(h); }
        u[n] = 0; MultiByteToWideChar(CP_UTF8, 0, u, -1, url, 300);
        _snwprintf(f, 700, L"%ls\\WebView2Loader.dll", dir);
        if (hidden_mode || !url[0]) FreeConsole();
        else if (!show_window(url, f, view, pi.hProcess, ready, tray_mode)) {
            _snwprintf(args, 320, L"\"%ls\"", url);
            ShellExecuteW(NULL, L"open", L"explorer.exe", args, NULL, SW_SHOWNORMAL);     /* no WebView2: use the browser */
            FreeConsole();
        } else ResetEvent(done);                /* the window is closed: the helper need not wait for a page any more */
    }
    WaitForSingleObject(pi.hProcess, INFINITE); GetExitCodeProcess(pi.hProcess, &rc);
    CloseHandle(pi.hProcess); CloseHandle(pi.hThread); return (int)rc;
}
static BOOL WINAPI closing(DWORD e) { if (e == CTRL_CLOSE_EVENT) { Sleep(300); cleanup(); } return e != CTRL_CLOSE_EVENT; }
int wmain(int argc, wchar_t **argv) {
    BOOL elevated = FALSE, noadmin = FALSE; wchar_t extra[256] = L"", cmd[8192]; int i;
    for (i = 1; i < argc; i++) {
        if (!wcscmp(argv[i], L"--elevated")) elevated = TRUE;
        else if (!wcscmp(argv[i], L"--no-admin")) noadmin = TRUE;
        else if (!wcscmp(argv[i], L"--tray")) tray_mode = noadmin = TRUE;       /* no question about admin rights at every sign-in */
        else if (!wcscmp(argv[i], L"--no-open") || !wcscmp(argv[i], L"--serve")) { if (!wcscmp(argv[i], L"--no-open")) hidden_mode = TRUE; wcscat(extra, L" "); wcscat(extra, argv[i]); }
    }
    GetModuleFileNameW(NULL, self, 1024);
    if (!hidden_mode && !elevated) {        /* already in the tray: show that one instead of starting another */
        HWND old = FindWindowW(L"ProgotifyStorageChorFinder", NULL); DWORD_PTR r = 0; DWORD pid;
        if (old) {
            GetWindowThreadProcessId(old, &pid); AllowSetForegroundWindow(pid);
            if (SendMessageTimeoutW(old, WM_APP + 2, 0, 0, SMTO_ABORTIFHUNG, 3000, &r) && r == 77) return 0;
        }
        if ((old = FindWindowW(L"ProgotifyStorageChorWaiting", NULL)) != NULL) {
            if (tray_mode) return 0;
            SendMessageTimeoutW(old, WM_APP + 3, 0, 0, SMTO_ABORTIFHUNG, 3000, &r);       /* only waiting: this one takes over */
        }
    }
    if (tray_mode) {
        /* let go of the console first: closed later, its old handle numbers may already belong to something else */
        freopen("NUL", "w", stdout); freopen("NUL", "w", stderr); freopen("NUL", "r", stdin);
        FreeConsole(); if (!wait_in_tray()) return 0;
        wcscat(extra, L" --tray");              /* no black window: the widget shows how far the scan is */
    }
    SetConsoleTitleW(L"Progotify Storage Chor Finder");
    if (!elevated && !noadmin && !IsUserAnAdmin()) {
        printf("\n  Asking for administrator permission...\n");
        if ((INT_PTR)ShellExecuteW(NULL, L"runas", self, L"--elevated", NULL, SW_SHOWNORMAL) > 32) return 0;
        printf("  Permission not given. Continuing without it; some folders will stay hidden.\n");
    }
    SetConsoleCtrlHandler(closing, TRUE);
    if (!unpack(IsUserAnAdmin())) { if (tray_mode) MessageBoxW(NULL, L"টুলটা চালু করা যায়নি। ডিস্কে জায়গা নেই, বা অ্যান্টিভাইরাস আটকে দিয়েছে।", L"Progotify স্টোরেজ চোর Finder", MB_ICONWARNING); printf("\n  Could not prepare the tool (disk full or blocked by antivirus). Press Enter to close "); fflush(stdout); getchar(); cleanup(); return 1; }
    SetEnvironmentVariableW(L"PROGOTIFY_SELF", self); SetEnvironmentVariableW(L"PROGOTIFY_VIEW", view);
    { SECURITY_ATTRIBUTES sa = { sizeof sa, NULL, TRUE }; wchar_t n[32];
      done = CreateEventW(&sa, TRUE, FALSE, NULL); _snwprintf(n, 32, L"%llu", (unsigned long long)(ULONG_PTR)done); SetEnvironmentVariableW(L"PROGOTIFY_EVENT", n); }
    SHChangeNotify(SHCNE_ASSOCCHANGED, SHCNF_IDLIST, NULL, NULL);   /* make Explorer refresh cached icons */
    /* the script is a plain-text resource between two markers; nothing is written to the temp folder */
    _snwprintf(cmd, 8192, L"%ls -I -c \"import os;b=open(os.environ['PROGOTIFY_SELF'],'rb').read();k=b'#PROGOTIFY-'+b'SCRIPT#';"
        L"exec(compile(b.split(k)[1].decode('utf-8'),'storage_chor_finder.py','exec'))\" --no-admin%ls", py, extra);
    i = start(cmd); cleanup(); return i;
}
