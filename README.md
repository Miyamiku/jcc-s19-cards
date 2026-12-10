# 云顶之弈 S19 阵容图生成器

从腾讯官方云顶主题站（国服）+ tactics.tools + lolchess.gg + Riot Data Dragon 抓取数据，
生成可直接分享的浅樱色 PNG。

## 快速开始

首次克隆后，在项目目录运行以下命令安装依赖并获取国服详情。仓库自带的外服快照可直接用 `python tft.py list --foreign` 查询。

```bash
python -m pip install -r requirements.txt
python fetch_detail.py 35
```

```bash
python tft.py winrate          # 胜率榜一图流
python tft.py hot --n 12       # 热门阵容一图流（12 套）
python tft.py detail 薇恩      # 指定阵容的详细图
python tft.py random           # 随机抽一套热门阵容的详细图
python tft.py list             # 列出全部可用阵容
python tft.py status           # 查看本地数据新鲜度
python tft.py refresh --images # 重抓全部数据源并重出图片
```

## 每日自动抓取

定时逻辑在项目代码里（`daily_fetch.py`），不依赖任何外部平台。

```bash
python daily_fetch.py --install      # 注册为 Windows 计划任务，每天 12:00 执行
python daily_fetch.py --status       # 查看计划任务状态与下次运行时间
python daily_fetch.py --uninstall    # 移除计划任务
python daily_fetch.py --once         # 立即执行一次（计划任务调用的就是这条）
python daily_fetch.py --time 09:30 --install   # 改执行时刻
python daily_fetch.py                # 前台常驻模式（无计划任务权限时用）
```

注册后电脑开机即自动运行，不需要保持终端打开。
执行日志追加在 `daily_fetch.log`。

实现说明：`--install` 用 PowerShell 的 `Register-ScheduledTask` 注册，
不用 `schtasks.exe`（后者常被安全策略拦截）。

## 依赖

- Python 3.10+（`from __future__ import annotations` + `X | None` 语法）
- Pillow（裁边用）：`pip install -r requirements.txt`
- Chrome 或 Edge（无头截图）
- 其余全部用标准库，无 API key

## 指令产出

| 指令 | 产出 | 说明 |
|---|---|---|
| `winrate` | `胜率榜_S19.png` | 按登顶率排序，带外服对比列 |
| `hot` | 单页为 `热门阵容图_S19.png`，多页带 `_p1`、`_p2` 等后缀 | 默认每页 6 套，使用 `--per` 调整 |
| `detail` | `cards/NN_阵容名.png` | 单套详细图，含过渡变阵 |
| `random` | `cards/NN_阵容名.png` | 从登场率前 12 里随机 |

## 数据源

| 源 | 用途 | 文件 |
|---|---|---|
| 腾讯官方云顶主题站 | 国服阵容榜、站位、装备、星级、符文、变阵 | `qq_official_s19_detail.json` |
| 腾讯官方扩展维度 | 棋子榜/装备榜/羁绊榜/双装备/三装备/对局概览 | `sources/qq_official_extra.json` |
| tactics.tools API | 外服 Master+/Diamond+/Emerald+/Platinum+ 四档 | `sources/tactics_tools.json` |
| lolchess.gg | 官方缺详情时的星级/出装/符文兜底 | `sources/lolchess_gg.json` |
| Riot Data Dragon | 棋子/装备/羁绊静态数据 | `sources/ddragon_static.json` |

## 关键口径

**胜率榜必须加样本门槛。** 官方榜尾部会混入样本仅 20–30 局的阵容，登顶率能到 85%，
纯属小样本噪声。默认 `--min 50` 过滤，并按 **Wilson 置信下界**（z=1.96）排序而非原始登顶率。

**抓取时剔除异常记录。** 官方榜尾部会混入残缺阵容（棋子数 < 7），
以及 `top1_cnt > comp_s`、`top4_cnt` 远超样本这类统计上不可能的记录。
注意 `top4_cnt` 与 `comp_s` 存在约 6% 的口径差异，只有超出 15% 才判异常，避免误杀。

**版本号动态获取。** `fetch_detail.py` 通过 `tft_recent_versions` 接口取当前版本与统计日期，
不硬编码，换赛季不会失效。可用 `--version` / `--date` 手动指定。

**双服不可直接横比。** 不同服务器、不同版本节奏，数值只做趋势参考。
外服阵容按棋子集合 Jaccard ≥ 0.6 才与国服配对，匹配度不足的不强行对比。

**示意站位。** 标注「示意站位」的阵容是官方无站位数据，按棋子射程自动排布，仅供参考。

**前四率与登顶率已做 100% 截断。**

## 文件结构

```
tft.py                      统一入口（7 个子命令）
daily_fetch.py              每日定时抓取（Windows 计划任务）
make_card_images.py         一图流表格 + 单张详细图渲染
make_hot_comp_image.py      热门阵容图（双服合并）
fetch_tft_meta.py           抓官方阵容榜 + tactics.tools 页面
fetch_detail.py             抓官方详情（动态版本号 + 数据校验）
fetch_multi_sources.py      抓 tactics.tools API / lolchess.gg / Data Dragon
make_multi_report.py        生成跨源对比报告
sources/                    多源 JSON 与报告
cards/                      单张详细阵容图
```

## 已知限制

- 官方 `tft_lineup_all_detail` 对部分阵容恒返回空详情，换参数组合也无效，
  这类阵容的星级/符文靠 lolchess.gg 兜底。
- 官方海克斯榜 `tft_augment_rank` 返回 `not in white list`，需登录态，未接入。
- Data Dragon 的 `tft-augment.json` 稳定 403，脚本自动跳过。
- CommunityDragon 只到 Set18，无 S19 数据，已放弃。
- `tft_lineup_group_list` 的 `time_type=v` 返回旧赛季 ID 空间，无法映射 S19，已弃用。
