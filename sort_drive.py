r"""Sort a folder into All Photos, All Videos, All Docs and Everything Else.

Nothing is moved unless you pass --apply. See README.md.
"""
import argparse
import json
import os
import shutil
import sys
import time
import zipfile
from pathlib import Path

PHOTO = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".heic", ".heif",
         ".tif", ".tiff", ".raw", ".cr2", ".cr3", ".nef", ".arw", ".dng"}
# .ts is left out on purpose: it is usually TypeScript, not video
VIDEO = {".mp4", ".mkv", ".mov", ".avi", ".wmv", ".flv", ".webm", ".m4v",
         ".3gp", ".mpg", ".mpeg", ".mts", ".m2ts"}

DOC = {".pdf", ".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx", ".txt",
       ".rtf", ".odt", ".ods", ".odp", ".csv", ".md"}

DESTS = ("All Photos", "All Videos", "All Docs", "Everything Else")
LOG = "sort_log.jsonl"
# never touched at all
SYSTEM = {"$recycle.bin", "recycler", "system volume information", "windows",
          "program files", "program files (x86)", "programdata",
          "steamlibrary", "xboxgames", "windowsapps"}
# folders holding these are projects or apps: kept whole
MARKERS = {".git", "package.json", "makefile", "cmakelists.txt", "pyvenv.cfg"}


def is_junction(path):
    attrs = getattr(os.lstat(path), "st_file_attributes", 0)
    return os.path.islink(path) or bool(attrs & 0x400)


def find_media(root, skipped=()):
    for folder, dirs, files in os.walk(root):
        here = Path(folder)
        if here != root:
            names = {n.lower() for n in dirs + files}
            if names & MARKERS or any(n.endswith((".dll", ".sln")) for n in names):
                print(f"KEPT WHOLE  {here}")
                dirs.clear()
                continue
        dirs[:] = [d for d in dirs
                   if d.lower() not in SYSTEM
                   and d not in ("node_modules", ".venv", "venv")
                   and not (here == root and d in DESTS)
                   and here / d not in skipped
                   and not is_junction(here / d)]
        for name in files:
            ext = Path(name).suffix.lower()
            if ext in PHOTO:
                yield here / name, "All Photos"
            elif ext in VIDEO:
                yield here / name, "All Videos"
            elif ext in DOC:
                yield here / name, "All Docs"


def free_name(path):
    new, i = path, 1
    while new.exists():
        new = path.with_name(f"{path.stem} ({i}){path.suffix}")
        i += 1
    return new


def move(src, dst, root, log, apply):
    if apply:
        dst.parent.mkdir(exist_ok=True)
        dst = free_name(dst)
    print(f"{src}  ->  {dst}")
    if not apply:
        return True
    # logged before moving, so a crash can't lose a record
    record = [str(src.relative_to(root)), str(dst.relative_to(root))]
    log.write(json.dumps(record) + "\n")
    log.flush()
    try:
        src.rename(dst)
    except OSError as e:
        print(f"  SKIPPED: {e}")
        return False
    return True


def sort(root, apply, skipped=()):
    log = open(root / LOG, "a", encoding="utf-8") if apply else None
    count = 0
    media = list(find_media(root, skipped))  # scan fully before moving anything
    for src, dest in media:
        count += move(src, root / dest / src.name, root, log, apply)

    planned = {src for src, _ in media}
    skip = {d.lower() for d in DESTS} | SYSTEM | {LOG}
    me = Path(__file__).resolve()
    for item in list(root.iterdir()):
        if (item.name.lower() in skip or item.resolve() == me
                or item in planned or item in skipped or is_junction(item)):
            continue
        move(item, root / "Everything Else" / item.name, root, log, apply)

    if log:
        log.close()
    print(f"\n{count} photos/videos/docs " + ("moved." if apply else "would move. Nothing changed."))


def unzip(root, only, skipped=()):
    """Extract every zip into Unzipped. Safe to rerun: finished zips are skipped."""
    base = root / "Unzipped"
    todo, need = [], 0
    for path in sorted(root.rglob("*")):
        if path.suffix.lower() != ".zip" or base in path.parents or not path.is_file():
            continue
        if any(folder in path.parents for folder in skipped):
            continue
        out = base / "_".join(path.relative_to(root).with_suffix("").parts)
        if out.exists():
            continue
        if only and not any(word in path.name.lower() for word in only):
            continue
        try:
            with zipfile.ZipFile(path) as z:
                need += sum(i.file_size for i in z.infolist())
        except Exception as e:
            print(f"BAD ZIP  {path}: {e}")
            continue
        todo.append((path, out))
    free = shutil.disk_usage(root).free
    print(f"{len(todo)} zips to extract, need {need / 1e9:.1f} GB, free {free / 1e9:.1f} GB")
    if need > free * 0.9:
        sys.exit("Not enough free space. Nothing extracted.")
    failed = []
    for n, (path, out) in enumerate(todo, 1):
        print(f"[{n}/{len(todo)}] {path.name}", flush=True)
        part = out.with_name(out.name + ".partial")
        try:
            with zipfile.ZipFile(path) as z:
                for info in z.infolist():
                    made = z.extract(info, part)
                    if not info.is_dir():
                        try:
                            stamp = time.mktime(info.date_time + (0, 0, -1))
                            os.utime(made, (stamp, stamp))
                        except (ValueError, OverflowError, OSError):
                            pass  # odd date in the zip: keep the file anyway
            if part.exists():
                part.rename(out)
        except Exception as e:
            failed.append(f"{path.name}: {e}")
    print(f"Done. {len(failed)} zips failed.")
    for f in failed:
        print("  FAILED", f)


def undo(root):
    path = root / LOG
    if not path.exists():
        sys.exit("No log found, nothing to undo.")
    failed = 0
    for line in reversed(path.read_text(encoding="utf-8").splitlines()):
        try:
            src, dst = (root / p for p in json.loads(line))
        except ValueError:
            continue  # half-written line left by a power cut
        if not dst.exists():
            continue
        if src.exists():
            print(f"CAN'T RESTORE (name taken): {dst}")
            failed += 1
            continue
        src.parent.mkdir(parents=True, exist_ok=True)
        dst.rename(src)
    if not failed:
        path.unlink()
        for d in DESTS:
            folder = root / d
            if folder.is_dir() and not any(folder.iterdir()):
                folder.rmdir()
    print(f"Undo finished, {failed} problems.")


def main():
    # odd characters in filenames must never crash a run halfway
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        description="Sort a folder into All Photos, All Videos, All Docs and "
                    "Everything Else. Without --apply it only previews.")
    parser.add_argument("folder", help="folder or data drive to sort")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--apply", action="store_true", help="move the files")
    action.add_argument("--undo", action="store_true", help="put everything back")
    action.add_argument("--unzip", nargs="*", metavar="WORD",
                        help="extract zips; with words, only names containing one")
    parser.add_argument("--skip", action="append", default=[], metavar="SUBFOLDER",
                        help="leave this subfolder unsorted (repeatable)")
    args = parser.parse_args()

    full = os.path.abspath(args.folder)
    if os.name == "nt" and not full.startswith("\\\\"):
        full = "\\\\?\\" + full  # allow the very long paths in Takeout
    root = Path(full)
    if not root.is_dir():
        sys.exit(f"Not a folder: {root}")
    if (root / "Windows").exists():
        sys.exit("That's your Windows drive. Point me at a data drive or folder.")

    # a mistyped --skip must stop the run, not be silently ignored
    wanted = [root / name for name in args.skip]
    for folder in wanted:
        if not folder.is_dir():
            sys.exit(f"--skip folder not found: {folder}")

    if args.unzip is not None:
        unzip(root, [word.lower() for word in args.unzip], wanted)
    elif args.undo:
        undo(root)
    else:
        sort(root, args.apply, set(wanted))


if __name__ == "__main__":
    main()
