<div align="center">

<img src="assets/logo.png" alt="SecurePad logo" width="128" height="128">

# SecurePad

**A small, portable notepad for Windows in which every note is encrypted with its own password.**

<a href="https://github.com/oleksandrstriuk/secure-pad/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/oleksandrstriuk/secure-pad?label=release&color=2069c4"></a>
<a href="https://github.com/oleksandrstriuk/secure-pad/releases"><img alt="Downloads" src="https://img.shields.io/github/downloads/oleksandrstriuk/secure-pad/total?color=2069c4"></a>
<a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/github/license/oleksandrstriuk/secure-pad?color=2069c4"></a>
<br>
<img alt="Platform: Windows 10 | 11" src="https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D6">
<a href="#cryptography"><img alt="Encryption: AES-256-GCM" src="https://img.shields.io/badge/encryption-AES--256--GCM-2e7d32"></a>
<a href="#cryptography"><img alt="KDF: Argon2id" src="https://img.shields.io/badge/KDF-Argon2id-2e7d32"></a>
<img alt="Install: not required" src="https://img.shields.io/badge/install-not%20required-555555">
<a href="#development"><img alt="Python 3.9+" src="https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white"></a>

<br>

<a href="https://github.com/oleksandrstriuk/secure-pad/releases/latest/download/SecurePad-portable.zip"><img alt="Download SecurePad-portable.zip" src="https://img.shields.io/badge/Download-SecurePad--portable.zip-2069c4?style=for-the-badge"></a>

[Download](#download) · [Build from source](#building-the-portable-app) · [Usage](#using-the-portable-app) · [Security](#threat-model) · [File format](#file-format)

</div>

## Features

- 🔐 **One password per note.** Opening a note needs that note's password, and a
  wrong password never reveals partial content.
- 🧳 **Portable.** A folder with `SecurePad.exe` in it. No installer and no admin
  rights. It writes no registry entries and nothing outside its own folder.
- ⏱️ **Auto-lock.** An open note is closed after 5 minutes of inactivity.
- 🛡️ **Modern crypto.** Argon2id key derivation and AES-256-GCM, with every
  change to a file detected.

> [!WARNING]
> **There is no password recovery.** If you forget a note's password, that note
> is permanently lost. The app says this every time you set a password.

## Download

Get **[SecurePad-portable.zip](https://github.com/oleksandrstriuk/secure-pad/releases/latest/download/SecurePad-portable.zip)**
from the [latest release](https://github.com/oleksandrstriuk/secure-pad/releases/latest)
(Windows 10/11, 64-bit). Unzip it anywhere and run `SecurePad\SecurePad.exe`.
Each release lists the zip's SHA-256 checksum; you can check your copy with
`Get-FileHash SecurePad-portable.zip` in PowerShell.

The exe isn't code-signed, so Windows will likely show *"Windows protected your
PC"* the first time: click **More info → Run anyway**. If you'd rather not trust
a prebuilt binary, build it yourself from source as described below.

## Building the portable app

You need Windows 10 or 11 and [Python 3.9+](https://www.python.org/downloads/)
(the python.org installer includes Tkinter; the Microsoft Store version also
works).

```powershell
git clone https://github.com/oleksandrstriuk/secure-pad.git
cd secure-pad
powershell -ExecutionPolicy Bypass -File build.ps1
```

`-ExecutionPolicy Bypass` applies only to that one PowerShell process and
changes no settings.

The script creates `.venv-build\` in the project folder, installs
`cryptography` and PyInstaller into it, runs the unit tests (the build stops if
any fail) and produces:

```
dist\SecurePad\               <- the portable app, run SecurePad.exe
  SecurePad.exe
  _internal\                   bundled Python, Tk and cryptography
  README.txt
  notes\                       created on first run, one .spad file per note
dist\SecurePad-portable.zip    <- the same folder, zipped for copying
```

## Using the portable app

Unzip or copy the `SecurePad` folder anywhere (Desktop, Documents or a USB
stick) and run `SecurePad.exe`.

- **Notes** always stay in the `notes\` folder next to `SecurePad.exe`. Back
  them up by copying that folder. Help → About Security shows its location.
- **Read-only locations:** if the folder isn't writable (a locked USB stick, or
  `Program Files`), SecurePad shows an error and exits. It never quietly saves
  notes somewhere else.
- **First run:** the exe isn't code-signed, so Windows may show *"Windows
  protected your PC"*. Click **More info → Run anyway**. If you downloaded the
  zip, open its Properties and tick **Unblock** before extracting.
- **Antivirus:** some products are suspicious of PyInstaller apps in general.
  If yours quarantines `SecurePad.exe`, building it yourself (as above) and
  adding an exclusion is the usual fix.

| Action | How |
| --- | --- |
| New note | File → New Note or `Ctrl+N`. Asks for a title, then the password twice. |
| Open note | File → Open, `Ctrl+O`, or double-click a title in the left list. |
| Save | `Ctrl+S` |
| Close note | `Ctrl+W` (asks to save if there are changes) |
| Lock now | `Ctrl+L` |
| Rename / Change password / Delete | **Note** menu |

**Auto-lock:** after 5 minutes without keyboard or mouse activity, the open
note is closed and cleared from the window. Unsaved edits are saved first,
encrypted with the note's key, so no work is lost. The timer is paused while a
dialog is open.

Passwords for new notes must be at least 8 characters.

Optional environment variables:

- `SECUREPAD_DIR`: store notes in a different folder.
- `SECUREPAD_AUTOLOCK_MINUTES`: inactivity timeout (default `5`).

## Development

```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python run_securepad.py          # notes go to %USERPROFILE%\.securepad\notes
```

## Tests

```bash
python -m unittest -v
```

The tests cover: an encrypt/decrypt round trip (with fast and with the real
default KDF parameters), wrong password, tampered ciphertext, tampered title,
tampered nonce, truncated or garbage files, hostile KDF parameters, password
change, the file store, the portable notes-folder logic and the read-only
folder error.

## Code layout

| File | Purpose |
| --- | --- |
| `securepad/crypto.py` | Argon2id key derivation, AES-256-GCM, file format. No UI code. |
| `securepad/storage.py` | One file per note, atomic writes, title listing. |
| `securepad/app.py` | Tkinter UI, password dialogs, auto-lock, Windows startup tweaks. |
| `run_securepad.py` | Entry point (used by the PyInstaller build and for development). |
| `build.ps1`, `packaging/` | Portable Windows build: script, exe version info, README for the zip. |
| `assets/securepad.ico`, `assets/logo.png` | App icon and README logo. |
| `tests/` | Unit tests (`test_crypto.py`, `test_platform.py`). |

## Cryptography

- **KDF:** Argon2id from `cryptography`. Defaults: 64 MiB memory, 3 iterations,
  4 lanes, a 16-byte random salt per note and a 32-byte key. The parameters are
  stored in each file, so they can be raised later without breaking old notes.
  Passwords are Unicode-NFC-normalized before hashing.
- **Cipher:** AES-256-GCM with a fresh random 96-bit nonce on every save.
- **Associated data:** the whole header (including the title) is authenticated.
  Changing any byte, whether in the title, salt, KDF parameters, nonce or
  ciphertext, makes decryption fail.
- A failed GCM tag check is reported as *"Wrong password, or the note file is
  corrupted or was modified"*. AES-GCM checks the tag before releasing any
  plaintext, so partial content is never shown.
- **Changing a password** generates a new salt and key, and the note is
  re-encrypted with a new nonce.
- When reading a file, KDF parameters are bounds-checked (≤ 1 GiB memory,
  ≤ 20 iterations, ≤ 16 lanes). A malicious file therefore can't make the app
  hang or exhaust memory.

## File format

Each note is a separate file, `<16 random hex chars>.spad`. The file name is
random, so it reveals nothing about the title. All integers are big-endian.

```
offset  size  field
0       4     magic "SPAD"
4       1     format version (1)
5       1     KDF id (1 = Argon2id)
6       4     Argon2 time cost (iterations)
10      4     Argon2 memory cost (KiB)
14      4     Argon2 parallelism (lanes)
18      1     salt length (16)
19      16    salt
35      1     nonce length (12)
36      12    nonce
48      2     title length n (bytes)
50      n     title, UTF-8, plaintext (authenticated)
50+n    ...   AES-256-GCM ciphertext of the UTF-8 note body, followed by the 16-byte tag
```

### Design choice: titles are stored in plaintext

Each note has its own password, so an encrypted title could only be shown
after that note's password was entered. That defeats the purpose of a note
list. Titles are therefore **stored unencrypted but authenticated**: anyone who
can read the files can see the titles, but nobody can change them without
breaking decryption. Don't put secrets in titles. The UI says so wherever a
title is entered.

## Threat model

**SecurePad protects against:**

- Someone who gets the note files (stolen laptop or disk, backups, cloud-synced
  folder, a shared machine) but doesn't know the passwords. Each note is
  protected by its own password, and Argon2id makes guessing expensive.
- Tampering with or corruption of note files. This is detected and reported;
  modified content is never shown.
- Plaintext leaking to disk *from the app*. Note text and passwords are never
  written to disk, logs or temp files. Saves go through a temporary file in the
  notes folder that only ever contains ciphertext, then an atomic rename.
- A note left open on an unattended screen. Auto-lock closes it after N
  minutes, and the editor buffer, its undo history and the key are dropped.

**SecurePad does NOT protect against:**

- **Keyloggers, screen recorders or malware** running as your user (or as an
  administrator). They can capture passwords as you type them and read notes
  while they are open.
- **Memory forensics** on a running machine: cold-boot attacks, debuggers, or
  reading the process's memory. Decrypted text and the derived key are in RAM
  while a note is open. Python strings are immutable and can't be securely
  zeroed, so "clearing" means dropping every reference and running the garbage
  collector. Copies may remain in freed memory until they are overwritten.
- **Swap, hibernation files and crash dumps.** The operating system may write
  process memory to disk. Use full-disk encryption to cover this.
- **The clipboard.** Anything you copy out of a note is visible to other apps
  and to any clipboard history manager.
- **Weak passwords.** Argon2id slows guessing down but cannot save a password
  like `password1`.
- **Metadata:** titles, the number of notes, approximate note sizes and file
  modification times are all visible.
- **Deletion or rollback.** Anyone with write access to the folder can delete a
  note or replace it with an older valid version of the same note.
- **Forgotten passwords.** There is no recovery, by design.
- **Copies of the portable folder.** Anyone who copies the `SecurePad` folder
  gets the encrypted notes and their plaintext titles. The notes are still
  protected by their passwords.
- **Windows' own records.** The app writes nothing outside its folder, but
  Windows notes that an exe ran (Prefetch, recently-used program lists), just as
  it does for every program.

## Out of scope

Cloud sync, rich text, password recovery, and mobile.

## License

[MIT](LICENSE)
