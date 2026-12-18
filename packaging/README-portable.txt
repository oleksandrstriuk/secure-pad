SecurePad - portable encrypted notepad
======================================

Run:      double-click SecurePad.exe. No installation, no admin rights,
          no registry entries.

Notes:    stored in the "notes" folder next to SecurePad.exe (created on
          first run). Each note is a separate encrypted .spad file.
          The whole SecurePad folder can live on a USB stick.

Backup:   copy the "notes" folder somewhere safe.

Passwords: every note has its own password. THERE IS NO PASSWORD RECOVERY.
          If you forget a note's password, that note is lost forever.

Titles:   note titles are NOT encrypted (so the list can be shown without
          passwords). Don't put secrets in titles.

Auto-lock: an open note is closed after 5 minutes without activity
          (unsaved edits are saved, encrypted, first). Ctrl+L locks now.

The folder must be writable. On a read-only location (a locked USB stick,
Program Files) SecurePad shows an error and stops instead of saving notes
somewhere else.

Windows may say "Windows protected your PC" the first time, because the
app is not code-signed: click "More info" then "Run anyway".
