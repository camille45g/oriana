#!/usr/bin/env python3
"""
Auto-update watch gallery:
1. Scan raw-images/ for new or updated images, compress to WebP in images/ and images/thumbs/ (skipping already processed files).
2. Rebuild images.json sorted by modification time descending (newest photos first).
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


def process_raw_images() -> tuple[int, int]:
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

    for src_path in raw_files:
        ext_clean = src_path.suffix.lstrip(".").lower()
        out_stem = f"{src_path.stem}_{ext_clean}" if stem_counts[src_path.stem] > 1 else src_path.stem
        out_name = f"{out_stem}.webp"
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

        print(f"  [压缩] {src_path.name} -> images/{out_name}")
        convert_to_webp(src_path, full_dst, thumb_dst)
        converted += 1

    return converted, skipped


def build_images_json() -> int:
    webp_files = [
        p for p in IMAGES_DIR.iterdir()
        if p.is_file() and p.suffix.lower() == ".webp"
    ]

    # Sort newest first (mtime descending), then by filename ascending for deterministic tie-breaking
    webp_files.sort(key=lambda p: (-p.stat().st_mtime, p.stem.lower()))

    entries = []
    for idx, p in enumerate(webp_files, 1):
        code = p.stem
        thumb_path = THUMBS_DIR / p.name
        if not thumb_path.exists():
            # Ensure thumb exists even if a .webp was placed directly in images/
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
            "series": get_series(code),
            "hasSpecText": code in SPEC_TEXT_CODES,
            "src": f"images/{p.name}",
            "thumb": f"images/thumbs/{p.name}",
            "width": w,
            "height": h,
            "sizeKB": round(st.st_size / 1024, 1),
            "updatedAt": updated_at,
        })

    with open(MANIFEST_PATH, "w", encoding="utf-8") as fp:
        json.dump(entries, fp, ensure_ascii=False, indent=2)
        fp.write("\n")

    return len(entries)


def run_git_sync() -> None:
    if not (ROOT_DIR / ".git").exists():
        print("[Git] 当前目录尚未初始化 Git 仓库，已跳过推送。")
        return

    print("\n[3/3] 正在同步到 GitHub 远程仓库...")
    subprocess.run(["git", "add", "."], cwd=ROOT_DIR, check=True)

    status = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=ROOT_DIR,
        capture_output=True,
        text=True,
        check=True,
    )
    if not status.stdout.strip():
        print("  没有检测到新改动，远程仓库已是最新状态。")
        return

    commit_res = subprocess.run(
        ["git", "commit", "-m", "update photos"],
        cwd=ROOT_DIR,
        capture_output=True,
        text=True,
    )
    if commit_res.returncode != 0:
        print("  [警告] git commit 失败：")
        print(commit_res.stderr or commit_res.stdout)
        return
    print("  已完成提交：update photos")

    remotes = subprocess.run(
        ["git", "remote"],
        cwd=ROOT_DIR,
        capture_output=True,
        text=True,
        check=True,
    )
    if not remotes.stdout.strip():
        print("  [提示] 尚未绑定 GitHub 远程仓库（origin），已跳过 git push。")
        return

    push_res = subprocess.run(
        ["git", "push"],
        cwd=ROOT_DIR,
        capture_output=True,
        text=True,
    )
    if push_res.returncode != 0:
        print("  [警告] git push 失败，请检查网络或 GitHub 登录凭证：")
        print(push_res.stderr or push_res.stdout)
        return
    print("  已成功推送到 GitHub！Cloudflare Pages 将在数秒内自动更新上线。")


def main() -> None:
    skip_git = "--no-git" in sys.argv
    print("========================================")
    print("       无标腕表图库 · 一键自动更新")
    print("========================================\n")

    print("[1/3] 扫描 raw-images 文件夹并压缩新增图片...")
    converted, skipped = process_raw_images()
    print(f"  完成：新增压缩 {converted} 张，自动跳过已处理 {skipped} 张。")

    print("\n[2/3] 生成最新 images.json（按时间倒序，新图排最前）...")
    total = build_images_json()
    print(f"  完成：images.json 共收录 {total} 款产品。")

    if not skip_git:
        run_git_sync()
    else:
        print("\n[3/3] 已通过 --no-git 跳过 Git 提交与推送。")

    print("\n全部完成！")


if __name__ == "__main__":
    main()
