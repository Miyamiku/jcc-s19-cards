#!/usr/bin/env python3
"""把 comp_diff.json 渲染成「金铲铲 vs 云顶」属性对比图。

规则（用户约定）：
- 数值完全一致 → 不出对比图，直接用云顶数据图
- 有差异 → 出对比图，左侧带角色头像，差异项标红

用法：
  python jcc_compare_image.py                 # 全部有差异的棋子
  python jcc_compare_image.py --unit 阿狸      # 指定棋子；一致时提示无需对比图
  python jcc_compare_image.py --out 对比.png
"""

from __future__ import annotations

import argparse
import io
import json
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BASE = Path(__file__).resolve().parent
DIFF = BASE / "sources" / "jcc" / "comp_diff.json"
CHESS = BASE / "chess.js"
CACHE = BASE / ".cache" / "portraits"
IMG_HOST = "https://game.gtimg.cn/images/lol/act/img/tft/champions/"

FONT_R = "/usr/share/fonts/HarmonyFont/Harmony-Regular.ttf"
FONT_B = "/usr/share/fonts/HarmonyFont/Harmony-Bold.ttf"

BG = (255, 247, 250)
HEAD = (248, 187, 208)
HEAD_TX = (120, 40, 70)
TEXT = (60, 50, 55)
DIFF_BG = (255, 228, 236)
DIFF_TX = (200, 30, 90)
LINE = (240, 210, 220)

COLS = [("", 96), ("棋子", 170), ("属性", 210), ("云顶", 170), ("金铲铲", 170), ("差值", 170)]
W = sum(c[1] for c in COLS)
PAD = 40
ROW_H = 76
HEAD_H = 64
AVATAR = 56


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def fmt(v) -> str:
    if isinstance(v, float):
        return f"{v:g}"
    return str(v)


def diff_text(f) -> str:
    if f["same"]:
        return "—"
    d = f["diff"]
    if isinstance(d, float):
        return f"{d:+g}"
    return f"{d:+d}"


def portrait_map() -> dict[str, str]:
    data = json.loads(CHESS.read_text(encoding="utf-8"))
    return {c.get("displayName"): c.get("name") for c in data.get("data", [])}


def fetch_portrait(file_name: str | None) -> Image.Image | None:
    if not file_name:
        return None
    CACHE.mkdir(parents=True, exist_ok=True)
    local = CACHE / file_name
    if not local.exists():
        try:
            req = urllib.request.Request(IMG_HOST + file_name, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=15) as r:
                local.write_bytes(r.read())
        except Exception:
            return None
    try:
        return Image.open(io.BytesIO(local.read_bytes())).convert("RGB")
    except Exception:
        return None


def round_avatar(img: Image.Image, size: int) -> Image.Image:
    img = img.resize((size, size))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size, size], radius=12, fill=255)
    out = Image.new("RGB", (size, size), BG)
    out.paste(img, (0, 0), mask)
    return out


def draw_table(rows, title, subtitle, out: Path, portraits: dict[str, Image.Image | None]) -> Path:
    body_h = ROW_H * len(rows)
    H = PAD * 2 + 90 + HEAD_H + body_h + 50
    img = Image.new("RGB", (W + PAD * 2, H), BG)
    d = ImageDraw.Draw(img)

    f_title = font(FONT_B, 40)
    f_sub = font(FONT_R, 24)
    f_head = font(FONT_B, 26)
    f_cell = font(FONT_R, 24)
    f_diff = font(FONT_B, 24)

    d.text((PAD, PAD), title, font=f_title, fill=(150, 40, 80))
    d.text((PAD, PAD + 56), subtitle, font=f_sub, fill=(140, 110, 120))

    y = PAD + 100
    x = PAD
    d.rounded_rectangle([PAD, y, PAD + W, y + HEAD_H], radius=12, fill=HEAD)
    for name, cw in COLS:
        if name:
            d.text((x + 16, y + (HEAD_H - 26) // 2 - 2), name, font=f_head, fill=HEAD_TX)
        x += cw

    y += HEAD_H
    for i, r in enumerate(rows):
        if i % 2 == 0:
            d.rectangle([PAD, y, PAD + W, y + ROW_H], fill=(255, 252, 253))
        x = PAD
        av = portraits.get(r["name"])
        if av is not None:
            img.paste(av, (x + (COLS[0][1] - AVATAR) // 2, y + (ROW_H - AVATAR) // 2))
        x += COLS[0][1]
        d.text((x + 16, y + (ROW_H - 24) // 2 - 2), r["name"], font=f_cell, fill=TEXT)
        x += COLS[1][1]
        d.text((x + 16, y + (ROW_H - 24) // 2 - 2), r["field"], font=f_cell, fill=TEXT)
        x += COLS[2][1]
        d.text((x + 16, y + (ROW_H - 24) // 2 - 2), r["pc"], font=f_cell, fill=TEXT)
        x += COLS[3][1]
        d.text((x + 16, y + (ROW_H - 24) // 2 - 2), r["jcc"], font=f_cell, fill=TEXT)
        x += COLS[4][1]
        if r["changed"]:
            d.rounded_rectangle([x + 8, y + 12, x + COLS[5][1] - 8, y + ROW_H - 12],
                                radius=8, fill=DIFF_BG)
            d.text((x + 22, y + (ROW_H - 24) // 2 - 2), r["diff"], font=f_diff, fill=DIFF_TX)
        else:
            d.text((x + 16, y + (ROW_H - 24) // 2 - 2), r["diff"], font=f_cell, fill=(160, 150, 155))
        d.line([PAD, y + ROW_H, PAD + W, y + ROW_H], fill=LINE, width=1)
        y += ROW_H

    foot = font(FONT_R, 20)
    d.text((PAD, H - PAD - 24), "数据源：云顶 chess.js × 金铲铲官方资料库（腾讯）", font=foot, fill=(170, 150, 158))
    img.save(out)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--unit", help="只出某个棋子的对照图")
    ap.add_argument("--out", help="输出文件名")
    args = ap.parse_args()

    data = json.loads(DIFF.read_text(encoding="utf-8"))
    ver = data["version"]
    sub = (f"云顶 {ver['pc_version']} / {ver['pc_season']}　·　"
           f"金铲铲 {ver['jcc_version']}　·　同赛季对比")
    pmap = portrait_map()

    def portraits_for(names):
        out = {}
        for n in names:
            p = fetch_portrait(pmap.get(n))
            out[n] = round_avatar(p, AVATAR) if p else None
        return out

    if args.unit:
        target = None
        for r in data["rows"]:
            if args.unit in r["name"]:
                target = r
                break
        if target is None:
            raise SystemExit(f"没找到棋子：{args.unit}")
        changed = [f for f in target["fields"] if not f["same"]]
        if not changed:
            print(f"{target['name']}：云顶与金铲铲 {len(target['fields'])} 项数值完全一致，"
                  f"按规则不出对比图，直接用云顶数据图即可。")
            return
        rows = [{
            "name": target["name"],
            "field": f["label"],
            "pc": fmt(f["pc"]),
            "jcc": fmt(f["jcc"]),
            "changed": not f["same"],
            "diff": diff_text(f),
        } for f in target["fields"]]
        out = Path(args.out or f"对比_{target['name']}.png")
        draw_table(rows, f"{target['name']} · 云顶 vs 金铲铲",
                   f"{sub}　·　{len(changed)} 项有差异", out, portraits_for([target["name"]]))
        print(f"对比图: {out.resolve()}（{len(changed)} 项差异）")
        return

    rows = []
    for r in data["rows"]:
        if not r["changed"]:
            continue
        for f in r["fields"]:
            if f["same"]:
                continue
            rows.append({
                "name": r["name"],
                "field": f["label"],
                "pc": fmt(f["pc"]),
                "jcc": fmt(f["jcc"]),
                "changed": True,
                "diff": diff_text(f),
            })
    if not rows:
        raise SystemExit("两边数值完全一致，没有差异项，无需对比图")
    out = Path(args.out or "金铲铲vs云顶_属性差异.png")
    draw_table(rows, "金铲铲 vs 云顶 · 棋子属性差异",
               f"{sub}　·　共 {len(rows)} 项差异", out,
               portraits_for(sorted({r["name"] for r in rows})))
    print(f"对比图: {out.resolve()}（{len(rows)} 项差异）")


if __name__ == "__main__":
    main()
