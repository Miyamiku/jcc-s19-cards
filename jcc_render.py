#!/usr/bin/env python3
"""HTML → PNG 渲染引擎（无头 Chrome 截图 + 自动裁边）。

从原 make_card_images.py 抽出的通用部分：样式表 CSS、page() 拼页、
find_chrome()/shoot()/trim()/render_png()。金铲铲的胜率榜与后续阵容图都复用这里。
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from tempfile import mkdtemp

from PIL import Image, ImageChops

BASE = Path(__file__).resolve().parent
PROFILE = BASE / ".render-prof"

CHROME = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "/opt/chrome-linux/chrome",
    "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
]

CSS = """
:root{
  --bg:#fdf2f4; --panel:#fffafb; --line:#f3d8de;
  --ink:#3d2b30; --ink-2:#7d6269; --ink-3:#b0969c;
  --tile:#ecccd3; --tile-hi:#f7dfe4; --tile-lo:#dcb3bd;
  --board:#fbeef1; --accent:#e2788f; --good:#3f8f6b; --bad:#d1584f;
  --c1:#9a8f92; --c2:#57a67a; --c3:#4f86c9; --c4:#a666cf; --c5:#e0a23a;
}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--ink);
  font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;
  -webkit-font-smoothing:antialiased}
.sheet{padding:26px 24px 22px}
.head{margin-bottom:16px}
.head h1{font-size:25px;letter-spacing:.5px}
.head .sub{color:var(--ink-2);font-size:13px;margin-top:6px}
.head .sub b{color:var(--ink)}
.foot{color:var(--ink-3);font-size:11px;line-height:1.65;margin-top:14px}

.card{background:var(--panel);border:1px solid var(--line);border-radius:18px;
  padding:18px;display:flex;flex-direction:column;gap:14px;
  box-shadow:0 1px 0 #fff inset,0 10px 26px -18px rgba(190,110,130,.6)}
.chead{display:flex;gap:12px;align-items:center}
.tier{flex:none;width:42px;height:42px;border-radius:12px;display:grid;place-items:center;
  font-weight:800;font-size:19px;color:#fff;background:#c9b6bb}
.tier.S{background:#e2788f}.tier.A{background:#eb9aa8}
.tier.B{background:#f0b6bf;color:#7d4b55}.tier.C{background:#f6d5da;color:#96656f}
.ttl{flex:1;min-width:0}
.ttl .nm{font-size:17px;font-weight:680;line-height:1.35}
.ttl .mt{color:var(--ink-3);font-size:12px;margin-top:3px}
.roster{flex:none;display:flex;flex-wrap:nowrap;gap:4px;justify-content:flex-end;align-items:flex-start}
.roster .u{width:40px;flex:none;display:flex;flex-direction:column;gap:2px}
.roster .u .im{width:40px;height:40px;border-radius:10px;overflow:hidden;border:2px solid transparent;background:#f7dfe4;display:block}
.roster .u.main .im{border-color:var(--accent)}
.roster .u .im img{width:100%;height:100%;object-fit:cover;display:block}
.roster .u .nm{font-size:9px;color:var(--ink-2);text-align:center;line-height:1.2;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.traits{display:flex;flex-wrap:wrap;gap:6px}
.tr{display:inline-flex;align-items:center;gap:5px;padding:3px 10px 3px 5px;
  border:1px solid var(--line);border-radius:999px;background:#fdeef1;font-size:12px}
.tr img{width:20px;height:20px;display:block;border-radius:50%;background:#6b4a53;padding:2px}
.tr i{font-style:normal;color:var(--ink-3)}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}
.sb{background:#fdeef1;border:1px solid var(--line);border-radius:11px;padding:8px 9px}
.sb .k{color:var(--ink-3);font-size:11px}
.sb .v{font-size:18px;font-weight:680;line-height:1.25;font-variant-numeric:tabular-nums}
.sb .d{font-size:11px;color:var(--ink-3)}
.sb .d.up{color:var(--good)}.sb .d.dn{color:var(--bad)}
.bar{height:3px;border-radius:2px;background:#f5d9df;margin-top:5px;overflow:hidden}
.bar span{display:block;height:100%;background:var(--accent)}
.sec{font-size:12px;color:var(--ink-2);font-weight:600;display:flex;align-items:center;gap:8px}
.sec::after{content:"";flex:1;height:1px;background:var(--line)}
.sec em{font-style:normal;color:var(--ink-3);font-weight:400}

.board{position:relative;background:var(--board);border:1px solid #f1d3da;
  border-radius:14px;overflow:hidden}
.board .hex,.board .unit{position:absolute}
.board .hex{clip-path:polygon(50% 0,100% 25%,100% 75%,50% 100%,0 75%,0 25%);
  background:linear-gradient(160deg,var(--tile-hi) 0%,var(--tile) 46%,var(--tile-lo) 100%)}
.board .unit{clip-path:polygon(50% 0,100% 25%,100% 75%,50% 100%,0 75%,0 25%);background:var(--c1)}
.board .unit img{position:absolute;inset:2px;width:calc(100% - 4px);height:calc(100% - 4px);
  clip-path:polygon(50% 0,100% 25%,100% 75%,50% 100%,0 75%,0 25%);
  object-fit:cover;display:block;background:#f7dfe4}
.board .unit.c2{background:var(--c2)}.board .unit.c3{background:var(--c3)}
.board .unit.c4{background:var(--c4)}.board .unit.c5{background:var(--c5)}
.board .unit.main{background:#e8a33c}
.board .unit .shade{position:absolute;left:0;right:0;bottom:0;height:20px;
  background:linear-gradient(to top,rgba(40,20,26,.8),rgba(40,20,26,0))}
.board .unit .tag{position:absolute;left:0;right:0;bottom:5px;text-align:center;
  font-size:10px;line-height:1;color:#fff;text-shadow:0 1px 2px rgba(0,0,0,.9)}
.stars{position:absolute;left:0;right:0;top:2px;display:flex;justify-content:center;gap:1px;
  z-index:3;pointer-events:none}
.stars i{display:block;width:var(--s);height:var(--s);clip-path:polygon(
  50% 0,61% 35%,98% 35%,68% 57%,79% 91%,50% 70%,21% 91%,32% 57%,2% 35%,39% 35%)}
.stars i.on{background:#ffd24a}
.stars i.off{background:rgba(255,255,255,.45)}
.front{position:absolute;right:12px;top:8px;font-size:11px;color:var(--ink-3)}
.back{position:absolute;right:12px;bottom:8px;font-size:11px;color:var(--ink-3)}

.equips{display:flex;flex-direction:column;gap:7px}
.eq{display:flex;align-items:center;gap:9px;font-size:12px}
.eq .who{width:86px;flex:none;color:var(--ink-2);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.eq .its{display:flex;gap:5px}
.eq .its img{width:28px;height:28px;border-radius:7px;background:#f7dfe4;display:block}
.eq .none{color:var(--ink-3)}

.vars{display:grid;grid-template-columns:repeat(2,1fr);gap:10px}
.var{border:1px solid var(--line);border-radius:12px;padding:9px;background:#fffcfd}
.var .vh{display:flex;justify-content:space-between;align-items:baseline;font-size:12px;margin-bottom:7px}
.var .vh b{font-size:13px}
.var .vh span{color:var(--ink-3);font-size:11px}
.var .vu{color:var(--ink-2);font-size:11px;margin-top:7px;line-height:1.5}

.keys{display:flex;gap:8px}
.key{flex:1;display:flex;align-items:center;gap:8px;border:1px solid var(--line);
  border-radius:11px;padding:6px 8px;background:#fffcfd}
.key img{width:34px;height:34px;border-radius:8px;display:block;background:#f7dfe4}
.key .kn{font-size:12px;font-weight:600}
.key .ks{font-size:11px;color:var(--ink-3)}
.augs{display:flex;gap:8px}
.aug{flex:1;display:flex;align-items:center;gap:7px;border:1px solid var(--line);
  border-radius:11px;padding:6px 8px;background:#fffcfd}
.aug img{width:28px;height:28px;border-radius:7px;display:block;background:#f7dfe4}
.aug .an{font-size:12px;line-height:1.3}
.aug .aa{font-size:11px;color:var(--ink-3)}

.tbl{background:var(--panel);border:1px solid var(--line);border-radius:18px;overflow:hidden;
  box-shadow:0 1px 0 #fff inset,0 10px 26px -18px rgba(190,110,130,.6)}
.row{display:grid;grid-template-columns:30px 44px 1fr 176px 78px 78px 78px 92px;
  align-items:center;gap:12px;padding:9px 16px;border-bottom:1px solid #f7e4e8}
.row:last-child{border-bottom:none}
.row.hd{background:#fdeef1;font-size:12px;color:var(--ink-2);font-weight:600;padding:10px 16px}
.row .rk{width:26px;height:26px;border-radius:8px;background:#f3c3cd;color:#6d3d49;
  display:grid;place-items:center;font-size:12px;font-weight:700}
.row .rk.t1{background:var(--accent);color:#fff}
.row .cf{width:40px;height:40px;border-radius:10px;overflow:hidden;border:2px solid var(--accent);
  background:#f7dfe4}
.row .cf img{width:100%;height:100%;object-fit:cover;display:block}
.row .nm{font-size:13px;font-weight:600;line-height:1.35}
.row .tg{font-size:11px;color:var(--ink-3);margin-top:1px}
.row .trs{display:flex;gap:4px;flex-wrap:wrap}
.row .trs img{width:22px;height:22px;display:block;border-radius:50%;background:#6b4a53;padding:2px}
.row .num{font-size:14px;font-weight:650;font-variant-numeric:tabular-nums;text-align:right}
.row .num small{display:block;font-size:10px;color:var(--ink-3);font-weight:400}
.row .num.em{color:var(--accent)}
.row .num.fo{color:#5b8fb8}
.row .num.fo.none{color:var(--ink-3);font-weight:400}
"""



def page(body, width):
    return ("<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'>"
            "<style>%s</style></head><body style='width:%dpx'>%s</body></html>"
            % (CSS, width, body))


def find_chrome():
    for c in CHROME:
        if Path(c).exists():
            return c
    raise RuntimeError("未找到 Chrome / Edge")


def shoot(html_path, png_path, width, height):
    extra = ["--no-sandbox", "--disable-dev-shm-usage", "--disable-crashpad"] \
        if "/" == str(html_path)[0] or Path("/opt/chrome-linux/chrome").exists() else []
    # profile 用固定目录复用：每次新建会生成上千个文件，删的时候容易被安全策略拦下，
    # 还会把 13 MB 残留留在项目里。复用后单次渲染只剩 html + png 两个临时文件。
    PROFILE.mkdir(exist_ok=True)
    subprocess.run(
        [find_chrome(), "--headless=new", "--disable-gpu", "--hide-scrollbars",
         f"--user-data-dir={PROFILE}", "--force-device-scale-factor=2",
         "--window-size=%d,%d" % (width, height), "--virtual-time-budget=15000",
         "--screenshot=%s" % png_path, html_path.as_uri()] + extra,
        capture_output=True, timeout=240, check=True)
    if not png_path.exists():
        raise RuntimeError("截图失败 %s" % png_path)


def trim(png_path):
    with Image.open(png_path) as source:
        im = source.convert("RGB")
    w, h = im.size
    # Pillow 按像素中心变换；此偏移精确抽取原图的 0、7、14… 列。
    sample = im.transform(((w + 6) // 7, h), Image.Transform.AFFINE,
                          (7, 0, -3, 0, 1, 0), Image.Resampling.NEAREST)
    bg = Image.new("RGB", sample.size, im.getpixel((2, 2)))
    red, green, blue = ImageChops.difference(sample, bg).split()
    delta = ImageChops.add(ImageChops.add(red, green), blue)
    bounds = delta.point(lambda v: 255 if v > 12 else 0).getbbox()
    if bounds and bounds[3] + 10 < h:
        im.crop((0, 0, w, bounds[3] + 10)).save(png_path)


def render_png(html, out, width, height):
    """每次独立截图，裁边成功后再替换目标图片。

    临时目录必须显式清理：Windows 上 Chrome 会短暂占住 profile 目录，
    TemporaryDirectory 的自动清理会失败并把 13 MB 残留留在项目里。
    """
    tmp = Path(mkdtemp(dir=str(out.parent), prefix="tmp-render-"))
    try:
        hp = tmp / "card.html"
        png = tmp / "card.png"
        hp.write_text(html, encoding="utf-8")
        shoot(hp, png, width, height)
        trim(png)
        png.replace(out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out


