#!/usr/bin/env python3
"""
Auto-update watch gallery:
1. Scan raw-images/ for new or updated images, compress to WebP in images/ and images/thumbs/ (skipping already processed files).
2. Rebuild images.json sorted by modification time descending (newest photos first), with compatible movement and case size specs.
3. Run git add ., git commit -m "update photos", and git push.
"""

import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageOps

ROOT_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT_DIR / "raw-images"
IMAGES_DIR = ROOT_DIR / "images"
THUMBS_DIR = IMAGES_DIR / "thumbs"
MANIFEST_PATH = ROOT_DIR / "images.json"

SUPPORTED_EXTS = {".jpg", ".jpeg", ".png", ".jfif", ".webp", ".bmp", ".tif", ".tiff"}
FULL_MAX_DIM = 1600
FULL_QUALITY = 85
THUMB_MAX_DIM = 560
THUMB_QUALITY = 80

# Known models with generic watch-spec text at 6 o'clock (e.g. AUTOMATIC / WATER RESISTANT)
SPEC_TEXT_CODES = {
    "6001-2", "6001-3", "6001-4", "6001-5", "6001-6", "6001",
    "60012-4", "60015-6", "60015-7",
    "6005-1", "6005-2", "6005-3", "6005-4", "6005",
    "6008-1", "6008-3", "6008-4", "6008",
    "6010-1", "6010-2", "6010-3", "6010-4 (2)", "6010-4", "6010",
    "6014",
    "6015-1", "6015-2", "6015-3", "6015-4", "6015-6",
    "6015-7 (2)", "6015-8 (2)", "6015-8", "6015",
    "6041-1", "6041-2", "6041-3", "6041-4", "6041",
}

# Series -> (Compatible Movement with Brand, Case Diameter)
# Rules based on factory spec sheets + bezel inspection (24h bezel GMT -> Seiko NH34 only)
SERIES_SPECS: dict[str, tuple[str, str]] = {
    # 009 & 09 are 6009 GMT models (24-hour bezel -> Seiko NH34 only, 41mm)
    "009": ("Seiko NH34", "41mm"),
    "09": ("Seiko NH34", "41mm"),
    # 901-904 & 9001-9008 chronographs -> Seiko VK63, 39mm
    "901": ("Seiko VK63", "39mm"),
    "902": ("Seiko VK63", "39mm"),
    "903": ("Seiko VK63", "39mm"),
    "904": ("Seiko VK63", "39mm"),
    "9000": ("Seiko VK63", "39mm"),
    # 5001 -> Seiko NH35 / NH36 / NH38, 36mm & 39mm
    "5001": ("Seiko NH35 / NH36 / NH38", "36mm / 39mm"),
    # 6002 family (including 6000/60007, 60012, 60015, 6021) -> Seiko NH35 / Miyota 8215, 36mm & 39mm
    "6000": ("Seiko NH35 / Miyota 8215", "36mm / 39mm"),
    "6002": ("Seiko NH35 / Miyota 8215", "36mm / 39mm"),
    "60012": ("Seiko NH35 / Miyota 8215", "36mm / 39mm"),
    "60015": ("Seiko NH35 / Miyota 8215", "36mm / 39mm"),
    "6021": ("Seiko NH35 / Miyota 8215", "36mm / 39mm"),
    # 6001 photos all have 24-hour GMT bezel -> Seiko NH34 only, 36mm / 40mm
    "6001": ("Seiko NH34", "36mm / 40mm"),
    # 6003 -> Seiko NH35 / NH34, 39mm
    "6003": ("Seiko NH35 / NH34", "39mm"),
    # 6005 fixed 24-hour GMT bezel -> Seiko NH34 only, 39mm
    "6005": ("Seiko NH34", "39mm"),
    "6006": ("Seiko NH35", "40mm"),
    "6007": ("Seiko NH35", "40mm"),
    # 6008 diver (60-min bezel) -> Seiko NH35 / Miyota 8215, 41mm
    "6008": ("Seiko NH35 / Miyota 8215", "41mm"),
    # 6009 diver (60-min bezel) -> Seiko NH35 / Miyota 8215, 41mm
    "6009": ("Seiko NH35 / Miyota 8215", "41mm"),
    # 6010 smooth bezel 3-hand -> Seiko NH35 / Miyota 8215, 41mm
    "6010": ("Seiko NH35 / Miyota 8215", "41mm"),
    "6011": ("Seiko NH35 / Miyota 8215", "41mm"),
    "6012": ("Seiko NH35", "36mm / 41mm"),
    "6013": ("Seiko NH35 / Miyota 8215", "41mm"),
    "6015": ("Seiko NH35", "40mm"),
    "6016": ("Seagull 1655", "41mm"),
    "6017": ("Seiko NH35", "40mm"),
    "6018": ("Seiko NH35", "41mm"),
    "6019": ("Seiko NH35", "41mm"),
    "6020": ("Seiko NH35", "40mm"),
    "6022": ("Seagull ST3600", "42mm"),
    "6023": ("Seagull ST3600", "43mm"),
    "6025": ("Seagull ST3600", "43mm"),
    "6026": ("Seiko NH35", "36mm / 39mm"),
    "6028": ("Seiko NH35", ""),
    "6029": ("Seagull ST3600", "42mm"),
    "6030": ("Seiko NH35", "42mm"),
    "6031": ("Seiko NH35", ""),
    "6032": ("Seiko NH35 / Miyota 8215", ""),
    "6033": ("Seiko NH35 / Miyota 8215", ""),
    # 6034 cushion diver open-heart + 24h subdial -> Seiko NH39, 42mm
    "6034": ("Seiko NH39", "42mm"),
    "6041": ("Seiko NH35", ""),
    "6050": ("Seagull ST3600", ""),
    "6052": ("ETA 2824 / HKPT PT5000 / Seagull ST2130", "39mm"),
}


def get_series(code: str) -> str:
    m = re.match(r"^(\d+)", code)
    if not m:
        return "Other"
    num = m.group(1)
    if num.startswith("6000") and len(num) == 5:
        return "6000"
    if num.startswith("900"):
        return "9000"
    return num


def get_specs(series: str) -> tuple[str, str]:
    return SERIES_SPECS.get(series, ("", ""))


def convert_to_webp(src_path: Path, full_dst: Path, thumb_dst: Path) -> None:
    with Image.open(src_path) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
            bg = Image.new("RGB", im.size, (255, 255, 255))
            im_rgba = im.convert("RGBA")
            bg.paste(im_rgba, mask=im_rgba.split()[-1])
            im = bg
        else:
            im = im.convert("RGB")

        full_im = im.copy()
        full_im.thumbnail((FULL_MAX_DIM, FULL_MAX_DIM), Image.Resampling.LANCZOS)
        full_im.save(full_dst, "WEBP", quality=FULL_QUALITY, method=6)

        thumb_im = im.copy()
        thumb_im.thumbnail((THUMB_MAX_DIM, THUMB_MAX_DIM), Image.Resampling.LANCZOS)
        thumb_im.save(thumb_dst, "WEBP", quality=THUMB_QUALITY, method=6)

    # Preserve raw image timestamp so sorting reflects when the photo was added/modified
    st = src_path.stat()
    os.utime(full_dst, (st.st_atime, st.st_mtime))
    os.utime(thumb_dst, (st.st_atime, st.st_mtime))


def process_raw_images() -> tuple[int, int, int]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    THUMBS_DIR.mkdir(parents=True, exist_ok=True)

    raw_files = sorted(
        [p for p in RAW_DIR.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS],
        key=lambda p: p.name.lower(),
    )

    stem_counts: dict[str, int] = {}
    for p in raw_files:
        stem_counts[p.stem] = stem_counts.get(p.stem, 0) + 1

    converted = 0
    skipped = 0
    expected_names: set[str] = set()

    for src_path in raw_files:
        ext_clean = src_path.suffix.lstrip(".").lower()
        out_stem = f"{src_path.stem}_{ext_clean}" if stem_counts[src_path.stem] > 1 else src_path.stem
        out_name = f"{out_stem}.webp"
        expected_names.add(out_name)
        full_dst = IMAGES_DIR / out_name
        thumb_dst = THUMBS_DIR / out_name

        # Skip if already processed and up-to-date
        if (
            full_dst.exists()
            and thumb_dst.exists()
            and full_dst.stat().st_mtime >= src_path.stat().st_mtime - 1
        ):
            skipped += 1
            continue

        print(f"  [COMPRESS] {src_path.name} -> images/{out_name}")
        convert_to_webp(src_path, full_dst, thumb_dst)
        converted += 1

    # Remove stale WebP files if raw-images/ is populated and an old output no longer matches
    removed = 0
    if expected_names:
        for old_webp in list(IMAGES_DIR.glob("*.webp")):
            if old_webp.name not in expected_names:
                old_webp.unlink(missing_ok=True)
                (THUMBS_DIR / old_webp.name).unlink(missing_ok=True)
                print(f"  [CLEANUP] Removed stale images/{old_webp.name}")
                removed += 1

    return converted, skipped, removed


def build_images_json() -> int:
    webp_files = [
        p for p in IMAGES_DIR.iterdir()
        if p.is_file() and p.suffix.lower() == ".webp"
    ]

    # Sort newest first (mtime descending), then by filename ascending
    webp_files.sort(key=lambda p: (-p.stat().st_mtime, p.stem.lower()))

    entries = []
    for idx, p in enumerate(webp_files, 1):
        code = p.stem
        series = get_series(code)
        movement, case_size = get_specs(series)

        thumb_path = THUMBS_DIR / p.name
        if not thumb_path.exists():
            with Image.open(p) as im:
                im = im.convert("RGB")
                im.thumbnail((THUMB_MAX_DIM, THUMB_MAX_DIM), Image.Resampling.LANCZOS)
                im.save(thumb_path, "WEBP", quality=THUMB_QUALITY, method=6)

        with Image.open(p) as im:
            w, h = im.size

        st = p.stat()
        updated_at = datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat()

        entries.append({
            "index": idx,
            "no": f"NO.{idx:03d}",
            "code": code,
            "series": series,
            "movement": movement,
            "caseSize": case_size,
            "hasSpecText": code in SPEC_TEXT_CODES,
            "src": f"images/{p.name}",
            "thumb": f"images/thumbs/{p.name}",
            "width": w,
            "height": h,
            "sizeKB": round(st.st_size / 1024, 1),
            "updatedAt": updated_at,
        })

    with open(MANIFEST_PATH, "w", encoding="utf-8", newline="\n") as fp:
        json.dump(entries, fp, ensure_ascii=False, indent=2)
        fp.write("\n")

    return len(entries)


def run_git_sync() -> bool:
    if not (ROOT_DIR / ".git").exists():
        print("[Git] No .git directory found. Skipping git push.")
        return True

    print("\n[3/3] Syncing changes to GitHub...")
    subprocess.run(["git", "add", "."], cwd=ROOT_DIR, check=True)

    status = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=ROOT_DIR,
        capture_output=True,
        text=True,
        check=True,
    )
    if not status.stdout.strip():
        print("  No new changes detected. Repository is already up to date.")
        return True

    commit_res = subprocess.run(
        ["git", "commit", "-m", "update photos"],
        cwd=ROOT_DIR,
        capture_output=True,
        text=True,
    )
    if commit_res.returncode != 0:
        print("  [ERROR] git commit failed:")
        print(commit_res.stderr or commit_res.stdout)
        return False
    print("  Committed: update photos")

    remotes = subprocess.run(
        ["git", "remote"],
        cwd=ROOT_DIR,
        capture_output=True,
        text=True,
        check=True,
    )
    if not remotes.stdout.strip():
        print("  [INFO] No git remote configured. Skipping git push.")
        return True

    push_res = subprocess.run(
        ["git", "push"],
        cwd=ROOT_DIR,
        capture_output=True,
        text=True,
    )
    if push_res.returncode != 0:
        print("  [ERROR] git push failed. Please check network/proxy or GitHub login:")
        print(push_res.stderr or push_res.stdout)
        return False
    print("  Pushed to GitHub successfully! Cloudflare Pages will auto-deploy shortly.")
    return True


def main() -> int:
    skip_git = "--no-git" in sys.argv
    print("========================================")
    print("     Watch Catalog - Auto Updater")
    print("========================================\n")

    print("[1/3] Scanning raw-images/ and compressing new photos...")
    converted, skipped, removed = process_raw_images()
    print(f"  Done: {converted} newly compressed, {skipped} skipped, {removed} stale removed.")

    print("\n[2/3] Generating images.json (newest photos first)...")
    total = build_images_json()
    print(f"  Done: {total} models listed in images.json.")

    if not skip_git:
        ok = run_git_sync()
        if not ok:
            return 1
    else:
        print("\n[3/3] Skipped git push (--no-git).")

    print("\nAll done!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
