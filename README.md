<div align="center">

# Progotify স্টোরেজ চোর Finder

<img src="docs/images/banner.png" alt="Progotify স্টোরেজ চোর Finder">

**কোন সফটওয়্যার আসলে আপনার কম্পিউটারের কত জায়গা খাচ্ছে, সেটা খুঁজে বের করে। চাইলে এক ক্লিকে ক্যাশ ও টেম্প ফাইল মুছে জায়গা খালি করে।**

[![Build and test](https://github.com/Munadil24/progotify-storage-chor-finder/actions/workflows/build.yml/badge.svg)](https://github.com/Munadil24/progotify-storage-chor-finder/actions/workflows/build.yml)
[![Free, not for sale](https://img.shields.io/badge/free-not_for_sale-b8f135.svg)](LICENSE)

<p>
<a href="https://github.com/Munadil24/progotify-storage-chor-finder/releases/latest/download/Progotify-Storage-Chor-Finder.exe"><img src="docs/images/download-windows-bn.png" height="72" alt="Windows ডাউনলোড"></a>
<a href="https://github.com/Munadil24/progotify-storage-chor-finder/releases/latest/download/Progotify-Storage-Chor-Finder-Mac.dmg"><img src="docs/images/download-mac-bn.png" height="72" alt="Mac ডাউনলোড"></a>
<a href="#buy-me-a-coffee"><img src="docs/images/coffee.png" height="72" alt="Buy me a coffee"></a>
</p>

[সব ভার্সন](https://github.com/Munadil24/progotify-storage-chor-finder/releases) · [English](README.en.md)

</div>

![রিপোর্টের প্রথম পাতা](docs/images/overview.webp)

<sub>ছবিগুলো Windows ভার্সনের, সাজানো ডেমো ডেটা দিয়ে নেওয়া। Mac-এও চেহারা একই।</sub>

## কেন দরকার

Windows-এর আনইনস্টল তালিকায় কোনো সফটওয়্যারের পাশে হয়তো লেখা 500 MB। কিন্তু AppData, ক্যাশ, টেম্প আর জমে থাকা সেটআপ ফাইল মিলিয়ে সেটা আসলে কয়েক GB দখল করে থাকতে পারে। Mac-এও একই অবস্থা, Finder-এ দেখা অ্যাপের সাইজের বাইরে অনেক কিছু জমে থাকে Library ফোল্ডারে। এই টুল সেই লুকানো চোরকে ধরে।

## ফিচার

- **আসল সাইজ:** ইনস্টল ফোল্ডার, AppData, ProgramData, ক্যাশ, টেম্প, রেজিস্ট্রি আর জমে থাকা সেটআপ ফাইল মিলিয়ে হিসাব। পাশে Windows কত দেখায় সেটাও থাকে।
- **ডায়াগ্রাম ও ট্রি:** গোল ডায়াগ্রামে ক্লিক করে ভিতরের ফোল্ডার দেখা যায়, তালিকায় পুরো ট্রি খোলা যায়।
- **ফোল্ডার খোলার বাটন:** এক ক্লিকে File Explorer বা Finder-এ সেই ফোল্ডার খোলে।
- **নিরাপত্তা সিগন্যাল:** কোনটা মোছা যায় আর কোনটা যায় না, কারণসহ।
- **এক ক্লিকে খালি:** সবুজ সিগন্যালের সব ফাইল একসাথে মোছে, শেষে দেখায় কত জায়গা খালি হলো।
- **রিফ্রেশ:** হাতে কিছু মুছলে বা আনইনস্টল করলে টুল বন্ধ না করেই এক ক্লিকে নতুন হিসাব। নিজে থেকে কখনো স্ক্যান করে না, শুধু চাপলে।
- **ফেলে যাওয়া ফোল্ডার:** আগে আনইনস্টল করা সফটওয়্যারের পড়ে থাকা ফোল্ডার আলাদা করে দেখায়।
- **দ্রুত:** পুরো ড্রাইভ না ঘেঁটে শুধু সফটওয়্যারের জায়গাগুলো একসাথে স্ক্যান করে।
- **কিছু ইনস্টল করতে হয় না:** একটাই ছোট ফাইল, Python-ও আলাদা লাগে না।
- **ইন্টারনেট লাগে না:** কোনো তথ্য কোথাও পাঠায় না।

## Windows-এ ব্যবহার

1. উপরের Windows বাটনে ক্লিক করুন, বা [এখান থেকে সরাসরি নামান](https://github.com/Munadil24/progotify-storage-chor-finder/releases/latest/download/Progotify-Storage-Chor-Finder.exe)।
2. ডাবল ক্লিক করুন, অ্যাডমিন পারমিশন চাইলে **Yes** দিন। No দিলেও চলবে, তবে কিছু ফোল্ডার বাদ পড়তে পারে।
3. স্ক্যান শেষে কালো উইন্ডো নিজেই বন্ধ হবে আর রিপোর্ট টুলের নিজের উইন্ডোতে খুলবে। ব্রাউজার বন্ধ রেখেই তার ক্যাশ মোছা যাবে।

Windows 10 বা 11 (64-bit) লাগবে। উইন্ডোটা Windows-এর WebView2 দিয়ে চলে, সেটা না থাকলে রিপোর্ট ব্রাউজারে খুলবে।

রিপোর্টের একটা কপি `App_Size_Report.html` নামে `.exe`-র পাশে থেকে যায়।

> **"Unknown publisher" সতর্কবার্তা:** ফাইলটায় এখনো ডিজিটাল সিগনেচার নেই, তাই Windows সতর্ক করতে পারে। **More info → Run anyway** চাপুন। ভরসা না হলে নিচের নিয়মে সোর্স কোড থেকে নিজেই বানিয়ে নিন।

## Mac-এ ব্যবহার

1. উপরের Mac বাটনে ক্লিক করুন, বা [এখান থেকে সরাসরি নামান](https://github.com/Munadil24/progotify-storage-chor-finder/releases/latest/download/Progotify-Storage-Chor-Finder-Mac.dmg)।
2. নামানো `.dmg` ফাইলটা খুলে অ্যাপটা পাশের **Applications** ফোল্ডারে টেনে আনুন।
3. Applications থেকে অ্যাপটা খুলুন। প্রথমবার macOS আটকে দেবে, নিচের নিয়মে একবার অনুমতি দিন।
4. স্ক্যানের সময় অন্য অ্যাপের ডেটা দেখার অনুমতি চাইলে **Allow** চাপুন। না দিলেও চলবে, তবে কিছু ফোল্ডার বাদ পড়বে।

macOS 13 বা নতুন লাগবে। Apple Silicon আর Intel, দুই ধরনের Mac-এই চলে।

> **প্রথমবার খোলার নিয়ম:** অ্যাপটায় Apple-এর পেইড ডেভেলপার সিগনেচার নেই, তাই macOS বলবে এটা যাচাই করা যায়নি। তখন **Done** চাপুন, **Move to Trash** চাপবেন না। এরপর **System Settings → Privacy & Security**-তে নিচে গিয়ে অ্যাপের নামের পাশে **Open Anyway** চাপুন আর পাসওয়ার্ড দিন। একবারই করতে হয়। অ্যাপ নামাবেন শুধু এই পেজ থেকে। ভরসা না হলে সোর্স কোড থেকে নিজেই বানিয়ে নিন।

পুরো হিসাব পেতে চাইলে **System Settings → Privacy & Security → Full Disk Access**-এ অ্যাপটা চালু করে আবার খুলুন।

## সিগন্যালের মানে

| সিগন্যাল | মানে | উদাহরণ |
|---|---|---|
| 🟢 **মোছা যায়** | সমস্যা হওয়ার কথা নয় | ক্যাশ, লগ, টেম্প ফাইল |
| 🟡 **ভেবে মুছুন** | কোনো কাজে লাগে, বা নিশ্চিত না | সেটিংস, লগইন, গেম, ভার্চুয়াল ডিস্ক |
| 🔴 **হাত দেবেন না** | মুছলে সমস্যা হবে | Windows বা macOS-এর নিজের জিনিস, ড্রাইভার, রেজিস্ট্রি, SSH কী |

![সিগন্যাল ও ফোল্ডারের ট্রি](docs/images/signals.webp)

## এক ক্লিকে খালি করা

| মোছার আগে তালিকা | শেষে ফলাফল |
|---|---|
| ![কোনগুলো মুছবে তার তালিকা](docs/images/clean.webp) | ![কত জায়গা খালি হলো](docs/images/result.webp) |

মোছার সময় যা মেনে চলে:

- শুধু সবুজ সিগন্যালের ফোল্ডারে হাত দেয়, আর মোছার ঠিক আগে প্রতিটা আবার যাচাই করে।
- ফোল্ডারটা রেখে শুধু ভিতরের ফাইল মোছে।
- চালু সফটওয়্যার বাদ দেয়, Windows-এ খোলা ফাইলও। কোন প্রোগ্রামটা চালু সেটা দেখায়, আর আপনি চাইলে সেখান থেকেই বন্ধ করা যায়। জোর করে বন্ধ করে শুধু আপনি আলাদা করে বললে।
- Windows-এ গত ২৪ ঘণ্টার টেম্প ফাইল রেখে দেয়। Mac-এ টেম্প ফাইলে হাতই দেয় না, শুধু ক্যাশ আর লগ মোছে।
- Mac-এ macOS-এর নিজের ক্যাশ, iCloud, Keychain বা iPhone-এর ব্যাকআপে কখনো হাত দেয় না।
- শর্টকাট লিংক (junction, symlink) ধরে অন্য ফোল্ডারে যায় না, OneDrive-এর অনলাইন ফাইলেও হাত দেয় না।

**মোছা ফাইল আর ফেরত আনা যায় না, Recycle Bin বা Trash-এও যায় না।** সিগন্যাল দেওয়া হয় ফোল্ডারের নাম আর ধরন দেখে, তাই জরুরি কিছু থাকলে আগে ব্যাকআপ রাখুন।

## সীমাবদ্ধতা

- কোন ফোল্ডার কোন সফটওয়্যারের, Windows বা macOS তা সব সময় লিখে রাখে না। টুলটা নাম মিলিয়ে বের করে। পুরোপুরি না মিললে পাশে **অনুমান** লেখা থাকে।
- রেজিস্ট্রির সাইজ আনুমানিক।
- Windows-এ হার্ড লিংক করা ফাইল (যেমন pnpm বা uv) একাধিকবার গোনা হতে পারে।
- Mac-এ APFS একই ফাইলের কপি একবারই জমা রাখে, তাই খালি হওয়া জায়গা হিসাবের চেয়ে কিছুটা কম হতে পারে।
- Documents, Downloads বা Desktop-এ রাখা ফাইল গোনা হয় না।

## নিজে বানাতে চাইলে

```
git clone https://github.com/Munadil24/progotify-storage-chor-finder
cd progotify-storage-chor-finder
python build.py
```

`.exe` বানাতে Python 3.12 আর MinGW-w64 লাগে। কম্পাইলার না থাকলে `python build.py --bat` দিন, তাতে একটা `.bat` ফাইল হবে যা আপনার ইনস্টল করা Python দিয়ে চলে। Mac-এর `.dmg` বানাতে Mac-এ Xcode Command Line Tools রেখে `python3 build.py --mac` দিন।

| ফাইল | কাজ |
|---|---|
| `src/scanner.py` | সফটওয়্যার খোঁজা, ফোল্ডার মেলানো, সিগন্যাল, মোছা |
| `src/worker.py` | একসাথে অনেক ফোল্ডার স্ক্যান করা |
| `src/report.html` | রিপোর্টের পেজ |
| `src/launcher.c`, `src/window.cpp` | `.exe` চালু করা আর তার উইন্ডো |
| `src/mac/` | Mac ভার্সনের ইঞ্জিন আর উইন্ডো (C++ ও Objective-C++) |
| `tests/` | মোছার নিরাপত্তা আর পুরো টুলের টেস্ট |

প্রতিটা আপডেটে GitHub-এর Windows, Apple Silicon Mac আর Intel Mac মেশিনে টেস্টগুলো চলে।

## সাহায্য করতে চাইলে

ভুল মালিক বা ভুল সিগন্যাল দেখলে [Issue](https://github.com/Munadil24/progotify-storage-chor-finder/issues) খুলুন, সাথে ফোল্ডারের নাম আর সফটওয়্যারের নাম দিন। স্ক্রিনশট দিলে ব্যক্তিগত তথ্য ঢেকে দেবেন।

## Buy me a coffee

টুলটা কাজে লাগলে বিকাশে এক কাপ কফি খাওয়াতে পারেন। QR স্ক্যান করুন, বা এই নম্বরে পাঠান: **01303780465**

<picture><img src="docs/images/bkash-qr.png" width="330" alt="বিকাশ QR কোড, 01303780465"></picture>

## লাইসেন্স

**সবার জন্য ফ্রি, কিন্তু বিক্রির জন্য নয়।** লাইসেন্স: [MIT + Commons Clause](LICENSE)।

- ✅ ব্যক্তিগত কাজে, স্কুলে বা অফিসে ব্যবহার করা যাবে
- ✅ কোড দেখা, বদলানো আর বিনামূল্যে শেয়ার করা যাবে, লাইসেন্সের লেখাটা রেখে
- ❌ এই টুল, বা মূলত এটা দিয়ে বানানো কিছু, টাকার বিনিময়ে বিক্রি করা যাবে না

Progotify নাম আর লোগো এই লাইসেন্সের মধ্যে পড়ে না। ব্যবহৃত অন্য জিনিসের লাইসেন্স [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) ফাইলে আছে।

<div align="center"><br><b>Progotify-র একটি প্রোডাক্ট</b> · <a href="https://progotify.com">progotify.com</a></div>
