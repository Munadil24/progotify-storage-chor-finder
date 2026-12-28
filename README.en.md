<div align="center">
<img src="assets/icon.png" width="130" alt="Progotify Storage Chor Finder icon">

# Progotify Storage Chor Finder

**Finds out how much disk space each Windows program really uses, and can clear caches and temp files in one click.**

<details>
<summary><a href="https://github.com/Munadil24/progotify-storage-chor-finder/releases/latest/download/Progotify-Storage-Chor-Finder.exe"><img src="docs/images/download-en.png" height="80" alt="Download for Windows"></a> <picture><img src="docs/images/coffee.png" height="80" alt="Buy me a coffee"></picture></summary>
<br>
<picture><img src="docs/images/bkash-qr.png" width="330" alt="bKash QR code, 01303780465"></picture>
</details>

[All versions](https://github.com/Munadil24/progotify-storage-chor-finder/releases) · [বাংলা](README.md)
</div>

![Report overview](docs/images/overview.webp)

<sub>"Chor" (চোর) is Bangla for thief. The report itself is in Bangla. Screenshots use demo data.</sub>

## What it does

- **Real size of every program:** install folder, AppData, ProgramData, caches, temp files, registry and leftover setup files, next to the size Windows shows.
- **Diagram and folder tree** you can click through, with a button that opens any folder in File Explorer.
- **Safety signals with a reason:** green (safe to delete), yellow (think first), red (leave alone).
- **One-click clean:** deletes only green items, after showing a list, then tells you how much space was freed.
- **Its own window**, so your browser can stay closed while its cache is cleaned. Open apps are listed with the program that is running and a button to close them.
- **Refresh button:** measures everything again after you delete or uninstall something by hand. It scans only when you press it.
- **Orphaned folders** left behind by programs you removed.
- **One file of about 3 MB.** Nothing to install, no Python needed, works offline and sends nothing anywhere.

## Use

Download `Progotify-Storage-Chor-Finder.exe` from [Releases](https://github.com/Munadil24/progotify-storage-chor-finder/releases/latest) and double-click it. Needs 64-bit Windows 10 or 11. The window uses WebView2, which comes with Windows; without it the report opens in your browser. The file is not code-signed yet, so Windows may show "Unknown publisher"; choose **More info → Run anyway**, or build it yourself.

## How cleaning stays safe

It rechecks every folder right before deleting, keeps the folder itself, skips open apps, files in use and temp files from the last 24 hours, and never follows links or touches cloud-only files. **Deleted files cannot be recovered.** Signals are based on folder names and types, so back up anything important.

## Limits

Windows does not record which program owns an AppData folder, so the tool matches by name and marks weaker matches as a guess (অনুমান). Registry sizes are estimates. Hard-linked files may be counted more than once. Documents, Downloads and Desktop are not counted.

## Build

`python build.py` (Python 3.12 and MinGW-w64), or `python build.py --bat` for a script version that needs no compiler. On Windows, run `python tests/test_safety.py` and `python tests/test_exe.py dist/Progotify-Storage-Chor-Finder.exe`.

## Licence

**Free for everyone, not for sale.** [MIT with the Commons Clause](LICENSE): use, change and share it freely, but do not sell it or a product that is mostly this tool. The Progotify name and logo are not included. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). A product of [progotify.com](https://progotify.com).
