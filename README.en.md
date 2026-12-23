# SyncShallot

[Nederlands](README.md) · **English**

<img src="syncshallot/assets/syncshallot.png" width="64" alt="SyncShallot icon">

The easiest way to synchronise your backup drives without leaving unnecessary files on your backups!

When you replace a file on your main drive, the old version often stays on your backup.
SyncShallot shows what is missing, what has changed and what only remains on the backup.
You choose what to update, set aside or delete. The source is protected by default.

![Comparing two folders with SyncShallot](docs/screenshots/syncshallot.png)

The current version is **1.3.5**.

## What it does

**Comparing**

- Compare two folders, including all subfolders and hidden files.
- Work with folders on your computer, USB drives and mounted network shares.
- Compare quickly by size and date, or check file contents thoroughly for greater certainty.
- View files side by side and search or filter for differences, extra destination files and conflicts.

**Synchronising**

- Copy new and changed files from the source to your backup.
- Decide which folder takes precedence, even when a file on the backup has a newer date.
- Keep the source protected, or deliberately allow changes to it for reverse or two-way synchronisation.
- Review and confirm all proposed actions first; compare again afterwards.

**Cleaning up and recovery**

- See which files only remain on your backup, such as an old video replaced by a better version in the source.
- Leave extra files in place, isolate them in a separate folder or delete them permanently.
- Preserve the original folder structure when isolating files, without including empty folders.
- Save overwritten files in a recovery folder first. You can manually restore isolated and saved files.
- A separate confirmation for permanent deletion, without a recycle bin or recovery copy.

**Finding duplicate files**

- Check a folder and its subfolders for identical files, even if their names differ.
- Verify contents with file hashes and a full content comparison; this finds exact copies, rather than photos that merely look alike.
- Choose which copy to keep in each group and leave, isolate or delete the others after confirmation.
- Review all actions first. The copy designated to be kept cannot be selected for cleanup.
- Preserve isolated copies with their folder structure so you can restore them manually.

**Workspace**

- Two linked panels with adjustable columns that remember their widths.
- Progress for the entire task and the current file, with the option to stop.
- Save folders and preferences as a profile for next time, and exclude files or folders.
- An interface that follows the light or dark colours of your Linux desktop.

**Help**

- A searchable manual in five languages through **Help → Manual** and **F1**, available offline.
- A clickable table of contents, search with highlighted matches and **Previous/Next** to browse topics.
- Practical guidance on comparing, synchronising, isolating, deleting and restoring. The manual can stay open alongside your work.

## Installation

**Windows 10 and 11 (x64)** — Run the [Windows installer (.exe)](https://github.com/rene-timmermans/SyncShallot/releases/download/v1.3.5/syncshallot-1.3.5-windows-x64-setup.exe) and open SyncShallot from the Start menu. Python and Qt are included.

**Linux** — Download the package for your distribution from the latest
[release](https://github.com/rene-timmermans/SyncShallot/releases/latest).
Your package manager installs the required dependencies automatically.
Then open SyncShallot from the applications menu, or run `syncshallot`.

Run the installation command in the folder where you downloaded the package.

| Distribution | Download 1.3.5 | Install | Uninstall |
|---|---|---|---|
| Arch Linux | [Arch package](https://github.com/rene-timmermans/SyncShallot/releases/download/v1.3.5/syncshallot-1.3.5-1-any.pkg.tar.zst) | `sudo pacman -U ./syncshallot-1.3.5-1-any.pkg.tar.zst` | `sudo pacman -R syncshallot` |
| Debian 13 / Ubuntu 26.04 or newer | [Debian/Ubuntu (.deb)](https://github.com/rene-timmermans/SyncShallot/releases/download/v1.3.5/syncshallot_1.3.5-1_all.deb) | `sudo apt install ./syncshallot_1.3.5-1_all.deb` | `sudo apt remove syncshallot` |
| Fedora | [Fedora (.rpm)](https://github.com/rene-timmermans/SyncShallot/releases/download/v1.3.5/syncshallot-1.3.5-1.noarch.rpm) | `sudo dnf install ./syncshallot-1.3.5-1.noarch.rpm` | `sudo dnf remove syncshallot` |

On Ubuntu, the universe repository must be enabled. The Debian/Ubuntu packages are not suitable for Ubuntu 24.04 or Debian 12.

## Language

SyncShallot is available in Dutch, English, German, French and Spanish.
Choose another language through **Options → Language**. Your choice is remembered on the next launch;
the manual is available in the same language.

## What's new

**[1.3.5](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.3.5)** Files visible through two paths no longer count as duplicates, and one inaccessible directory no longer stops a comparison. On Windows, read-only files and actions on deeper directories now work properly.

**[1.3.4](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.3.4)** Windows x64 installer with the application and offline manual.

**[1.3.3](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.3.3)** Cosmetic improvements: Find duplicate files uses the same framed layout as the main window, and the bottom scroll bar only appears when the columns do not fit.

**[1.3.2](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.3.2)** Cosmetic improvements: all controls sit in framed boxes with the title in the border, on two fixed lines, and progress sits next to the row actions so the table gets more room.

**[1.3.1](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.3.1)** Cosmetic improvements: folders, drop-down lists, buttons and tables line up in the same columns.

**[1.3.0](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.3.0)** While actions run you see the speed and the estimated time left. The progress bars are clearly labelled: the current file on top, the total underneath.

**[1.2.0](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.2.0)** Recovery copies and isolation can be switched off when you do not need them, a cleared recovery path stays empty and a lack of space shows how much is needed. Buttons no longer show a dotted frame.

**[1.1.1](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.1.1)** The summary above the results list is larger and bold, making the outcome easier to see.

**[1.1.0](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.1.0)** Find identical files within a folder and its subfolders, choose which copy to keep and isolate or delete the others. Clearer guidance when a recovery folder cannot be reached.

**[1.0.0](https://github.com/rene-timmermans/SyncShallot/releases/tag/v1.0.0)** First stable release, with a clear workspace, visible progress, isolation without empty folders and a complete offline manual.

All changes are listed in the [changelog](CHANGELOG.md).

## Licence

SyncShallot is free software under the [GNU General Public License v3.0 or later](LICENSE).
