# drive-sorter

Years of phone backups, Google Takeouts and "New folder (3)"? This pulls every photo, video and document into one place each, and puts whatever is left in a fourth folder.

```
All Photos/   All Videos/   All Docs/   Everything Else/
```

It's one Python file with no dependencies. I wrote it with Claude's help to clean up my family's drives, childhood photos included, so it's built to be careful.

## Before you run it

**Back up first, and sort the copy.** This script can't save you from a dying disk or a power cut.

```powershell
robocopy E:\ D:\Backup /E /XJ /R:1 /W:1 /A-:SH /XD "System Volume Information" '$RECYCLE.BIN'
```

## Usage

```powershell
python sort_drive.py "D:\Backup" --unzip            # optional: extract zips
python sort_drive.py "D:\Backup" > preview.txt      # see what would move
python sort_drive.py "D:\Backup" --apply            # move
python sort_drive.py "D:\Backup" --undo             # changed your mind
```

| Option | What it does |
|---|---|
| (none) | Preview only. Nothing moves. |
| `--apply` | Moves the files. |
| `--undo` | Puts them back using `sort_log.jsonl`. |
| `--unzip [WORD ...]` | Extracts zips into `Unzipped/`. `--unzip takeout photos` takes only names containing those words. Rerunning skips finished zips. |
| `--skip SUBFOLDER` | Leaves a folder unsorted. Repeat it for more: `--skip Movies --skip "Old PC/Drivers"` |

## How it decides

- Files are sorted by **extension**. It never looks inside them.
- Folders that look like code projects or programs (`.git`, `package.json`, `.dll` and so on) are kept whole. This check doesn't apply to the folder you point it at.
- Windows system folders and recycle bins are left alone, and it refuses to run on a drive with a `Windows` folder.
- Same name twice? Both are kept: `IMG_001.jpg`, `IMG_001 (1).jpg`.

## Things to know

- Folder structure is flattened inside the three media folders. Every `ME DOCS/...` file just becomes part of `All Docs`.
- Exact duplicates are **not** removed.
- Google Takeout keeps date-taken info in `.json` files. Those end up in `Everything Else`, so don't delete them.
- Zips inside zips stay zipped.
- `--undo` reverses moves only. Extracted files stay in `Unzipped/`.
- Keep `sort_log.jsonl` until you're sure. No log, no undo.
- Logs and previews contain your file names. Don't commit them.

## Tested

An earlier version of this script sorted about 49,000 and 44,000 files on Windows with no skipped moves. `--skip` and the newer command-line parsing have only been run through the automated tests, on Linux:

```
python -m unittest
```
