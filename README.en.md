<div align="center">
<img src="assets/icon.png" width="130" alt="Progotify Storage Chor Finder icon">

# Progotify Storage Chor Finder

**Finds out how much disk space each program on your Windows PC or Mac really uses, and can clear caches and temp files in one click.**

<p>
<a href="https://github.com/Munadil24/progotify-storage-chor-finder/releases/latest/download/Progotify-Storage-Chor-Finder.exe"><img src="docs/images/download-windows-en.png" height="72" alt="Download for Windows"></a>
<a href="https://github.com/Munadil24/progotify-storage-chor-finder/releases/latest/download/Progotify-Storage-Chor-Finder-Mac.dmg"><img src="docs/images/download-mac-en.png" height="72" alt="Download for Mac"></a>
<a href="#buy-me-a-coffee"><img src="docs/images/coffee.png" height="72" alt="Buy me a coffee"></a>
</p>

[All versions](https://github.com/Munadil24/progotify-storage-chor-finder/releases) · [বাংলা](README.md)
</div>

![The report on Windows, with the widget opened from the icon next to the clock](docs/images/windows.webp)

![The report on a Mac, with the widget opened from the menu bar](docs/images/mac.webp)

<sub>"Chor" (চোর) is Bangla for thief. The report itself is in Bangla. On top the Windows version, below it the Mac version, both with demo data.</sub>

## How it was made

This is a **vibe coded** project, built with [Claude](https://claude.ai). We made it to solve our own problem of disks that kept filling up. That is why the code is open to everyone and the tool is free, not for sale. Use it if it helps you, and tell us in [Issues](https://github.com/Munadil24/progotify-storage-chor-finder/issues) if something is wrong.

## What it does

- **Real size of every program:** install folder, AppData, ProgramData, caches, temp files, registry and leftover setup files, next to the size Windows shows. On a Mac: the app itself, its Library folders, containers, caches and logs.
- **Diagram and folder tree** you can click through, with a button that opens any folder in File Explorer or Finder.
- **Safety signals with a reason:** green (safe to delete), yellow (think first), red (leave alone).
- **One-click clean:** deletes only green items, after showing a list, then tells you how much space was freed.
- **For developers:** finds `node_modules`, `build`, `.next`, `target`, `venv` and similar folders in your projects and removes the ones you pick.
- **Its own window**, so your browser can stay closed while its cache is cleaned. Open apps are listed with the program that is running and a button to close them.
- **Menu bar widget (Mac):** click the drive icon in the menu bar to see how much cache and log data can go, and clean it from there. The app stays in the menu bar when you close its window; quit it from the widget or with Cmd+Q. It can start at login if you turn that on, and scans only once you open it.
- **Tray widget (Windows):** click the icon next to the clock (it may be behind the **^** arrow) to see what can go and clean it from there. The tool stays in the tray when you press X; right-click the icon to quit. The widget also shows how full the drive is and the three biggest programs. The first time, the tool asks whether the icon may stay: it then keeps a copy of itself in `%LOCALAPPDATA%\ProgotifyStorageChorFinder` and waits in the tray after sign-in (untick the box in the widget to stop that); it runs without admin rights and scans only when you click the icon.
- **Refresh button:** measures everything again after you delete or uninstall something by hand. It scans only when you press it.
- **Orphaned folders** left behind by programs you removed.
- **One small file.** No Python needed, works offline and sends nothing anywhere.

## Use on Windows

Download `Progotify-Storage-Chor-Finder.exe` from [Releases](https://github.com/Munadil24/progotify-storage-chor-finder/releases/latest) and double-click it. Needs 64-bit Windows 10 or 11. The window uses WebView2, which comes with Windows; without it the report opens in your browser. The file is not code-signed yet, so Windows may show "Unknown publisher"; choose **More info → Run anyway**, or build it yourself.

## Use on a Mac

Download the [`.dmg`](https://github.com/Munadil24/progotify-storage-chor-finder/releases/latest/download/Progotify-Storage-Chor-Finder-Mac.dmg), open it, drag the app to **Applications** and open it from there. Needs macOS 13 or newer, Apple silicon or Intel.

The app has no paid Apple developer signature, so macOS blocks it the first time. Choose **Done** (not Move to Trash), then go to **System Settings → Privacy & Security**, scroll down and choose **Open Anyway**. You only do this once. If macOS asks whether the app may see data from other apps, choose **Allow**; without it some folders are left out. For the full picture, turn the app on under **Full Disk Access** and open it again.

## How cleaning stays safe

It rechecks every folder right before deleting, keeps the folder itself, skips open apps, files in use and temp files from the last 24 hours, and never follows links or touches cloud-only files. On a Mac, one-click clean only empties caches and logs in your own home folder, never those of macOS itself, iCloud, Keychain or iPhone backups. **Deleted files cannot be recovered.** Signals are based on folder names and types, so back up anything important.

The developer clean-up is separate, and nothing is selected at first. It lists a folder only if the file that can recreate it (such as `package.json` or `Cargo.toml`) lies next to it and nothing inside is tracked by git. In JavaScript projects, `build`, `dist`, `out` and `coverage` must also be named in `.gitignore`. Projects with a running program, such as a dev server, are skipped. It searches all fixed drives on Windows and your home folder on a Mac, but not dot folders, installed programs, AppData, Program Files, OneDrive, or a Mac's Library and external drives. The folders you pick are removed completely.

## Limits

Neither system always records which program owns a folder, so the tool matches by name and marks weaker matches as a guess (অনুমান). Registry sizes are estimates. On Windows, hard-linked files may be counted more than once. On a Mac, APFS stores copies of a file only once, so slightly less space than expected may come free. Documents, Downloads and Desktop are not counted in the report; the developer search looks there only for projects.

## Build

`python build.py` (Python 3.12 and MinGW-w64), or `python build.py --bat` for a script version that needs no compiler. On a Mac: `python3 build.py --mac` with the Xcode command line tools. On Windows, run `python tests/test_safety.py` and `python tests/test_exe.py dist/Progotify-Storage-Chor-Finder.exe`.

## Buy me a coffee

If the tool helped, you can support it with bKash: scan the QR code or send to **01303780465**.

<picture><img src="docs/images/bkash-qr.png" width="330" alt="bKash QR code, 01303780465"></picture>

## Licence

**Free for everyone, not for sale.** [MIT with the Commons Clause](LICENSE): use, change and share it freely, but do not sell it or a product that is mostly this tool. The Progotify name and logo are not included. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). A product of [progotify.com](https://progotify.com).
