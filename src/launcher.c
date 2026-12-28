/* Progotify Storage Chor Finder - launcher. Runs the script stored in this file with the Python bundled in it. */
#include <windows.h>
#include <shellapi.h>
#include <shlobj.h>
#include <stdio.h>
#include <wchar.h>
#include <stdlib.h>
#include "LzmaDec.h"
static void *la(ISzAllocPtr p, size_t n) { return malloc(n); }
static void lf(ISzAllocPtr p, void *a) { free(a); }
static const ISzAlloc alloc = { la, lf };
static wchar_t self[1024], py[1200];
static HANDLE done;
static DWORD run(const wchar_t *cmd, BOOL quiet) {
    static wchar_t b[8192]; STARTUPINFOW si = { sizeof si }; PROCESS_INFORMATION pi; DWORD rc = 1;
    wcsncpy(b, cmd, 8191);
    if (!CreateProcessW(NULL, b, NULL, NULL, !quiet, quiet ? CREATE_NO_WINDOW : 0, NULL, NULL, &si, &pi)) return 9009;
    if (!quiet && done) {
        HANDLE w[2] = { pi.hProcess, done };
        if (WaitForMultipleObjects(2, w, FALSE, INFINITE) == WAIT_OBJECT_0 + 1) FreeConsole();  /* scan finished: close the black window */
    }
    WaitForSingleObject(pi.hProcess, INFINITE); GetExitCodeProcess(pi.hProcess, &rc);
    CloseHandle(pi.hProcess); CloseHandle(pi.hThread); return rc;
}
static wchar_t dir[600];
/* remove our own folders left behind when the PC was switched off; only our known file names, never through links */
static void stale(const wchar_t *base) {
    static const wchar_t *k[] = { L"python.exe", L"python312.dll", L"python312.zip", L"python312._pth", L"vcruntime140.dll", L"_ctypes.pyd",
                                  L"_socket.pyd", L"select.pyd", L"libffi-8.dll", L"LICENSE.txt" };
    wchar_t p[900]; WIN32_FIND_DATAW d; HANDLE h; int i;
    _snwprintf(p, 900, L"%lsProgotify-????????????", base);
    if ((h = FindFirstFileW(p, &d)) == INVALID_HANDLE_VALUE) return;
    do {
        if (!(d.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) || d.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) continue;
        for (i = 0; i < 10; i++) {
            _snwprintf(p, 900, L"%ls%ls\\%ls", base, d.cFileName, k[i]);
            if (!DeleteFileW(p) && !i && GetLastError() != ERROR_FILE_NOT_FOUND) break;   /* still running: leave it alone */
        }
        if (i == 10) { _snwprintf(p, 900, L"%ls%ls", base, d.cFileName); RemoveDirectoryW(p); }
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
    for (t = 0; t < 50; t++) {
        _snwprintf(dir, 600, L"%lsProgotify-%08lx%04x", base, GetTickCount() ^ (GetCurrentProcessId() << 12), t);
        if (CreateDirectoryW(dir, NULL)) break;          /* must be new, never reuse an existing folder */
    }
    if (t == 50) return FALSE;
    for (p = b; p < b + raw; p += n) {
        k = *(DWORD *)p; p += 4; nm[MultiByteToWideChar(CP_UTF8, 0, (char *)p, k, nm, 63)] = 0; p += k; n = *(DWORD *)p; p += 4;
        _snwprintf(f, 700, L"%ls\\%ls", dir, nm);
        h = CreateFileW(f, GENERIC_WRITE, 0, NULL, CREATE_NEW, 0, NULL);
        if (h == INVALID_HANDLE_VALUE || !WriteFile(h, p, n, &k, NULL) || k != n) return FALSE;
        CloseHandle(h);
    }
    free(b); _snwprintf(py, 1200, L"\"%ls\\python.exe\"", dir); return TRUE;
}
static void cleanup(void) {
    wchar_t f[700]; WIN32_FIND_DATAW d; HANDLE h; int t;
    for (t = 0; dir[0] && t < 20; t++) {
        _snwprintf(f, 700, L"%ls\\*", dir);
        if ((h = FindFirstFileW(f, &d)) != INVALID_HANDLE_VALUE) {
            do { _snwprintf(f, 700, L"%ls\\%ls", dir, d.cFileName); DeleteFileW(f); } while (FindNextFileW(h, &d));
            FindClose(h);
        }
        if (RemoveDirectoryW(dir)) return;
        Sleep(100);
    }
}
static BOOL WINAPI closing(DWORD e) { if (e == CTRL_CLOSE_EVENT) { Sleep(300); cleanup(); } return e != CTRL_CLOSE_EVENT; }
int wmain(int argc, wchar_t **argv) {
    BOOL elevated = FALSE, noadmin = FALSE; wchar_t extra[256] = L"", cmd[8192]; int i;
    for (i = 1; i < argc; i++) {
        if (!wcscmp(argv[i], L"--elevated")) elevated = TRUE;
        else if (!wcscmp(argv[i], L"--no-admin")) noadmin = TRUE;
        else if (!wcscmp(argv[i], L"--no-open") || !wcscmp(argv[i], L"--serve")) { wcscat(extra, L" "); wcscat(extra, argv[i]); }
    }
    GetModuleFileNameW(NULL, self, 1024);
    SetConsoleTitleW(L"Progotify Storage Chor Finder");
    if (!elevated && !noadmin && !IsUserAnAdmin()) {
        printf("\n  Asking for administrator permission...\n");
        if ((INT_PTR)ShellExecuteW(NULL, L"runas", self, L"--elevated", NULL, SW_SHOWNORMAL) > 32) return 0;
        printf("  Permission not given. Continuing without it; some folders will stay hidden.\n");
    }
    SetConsoleCtrlHandler(closing, TRUE);
    if (!unpack(IsUserAnAdmin())) { printf("\n  Could not prepare the tool (disk full or blocked by antivirus). Press Enter to close "); fflush(stdout); getchar(); cleanup(); return 1; }
    SetEnvironmentVariableW(L"PROGOTIFY_SELF", self);
    { SECURITY_ATTRIBUTES sa = { sizeof sa, NULL, TRUE }; wchar_t n[32];
      done = CreateEventW(&sa, TRUE, FALSE, NULL); _snwprintf(n, 32, L"%llu", (unsigned long long)(ULONG_PTR)done); SetEnvironmentVariableW(L"PROGOTIFY_EVENT", n); }
    SHChangeNotify(SHCNE_ASSOCCHANGED, SHCNF_IDLIST, NULL, NULL);   /* make Explorer refresh cached icons */
    /* the script is a plain-text resource between two markers; nothing is written to the temp folder */
    _snwprintf(cmd, 8192, L"%ls -I -c \"import os;b=open(os.environ['PROGOTIFY_SELF'],'rb').read();k=b'#PROGOTIFY-'+b'SCRIPT#';"
        L"exec(compile(b.split(k)[1].decode('utf-8'),'storage_chor_finder.py','exec'))\" --no-admin%ls", py, extra);
    i = (int)run(cmd, FALSE); cleanup(); return i;
}
