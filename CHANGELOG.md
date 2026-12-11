# 更新日志

## 2026-12-11 · 转为金铲铲专用，移除云顶遗留，新增两个数据源

### 项目转向

- 从云顶之弈 S19 转为**金铲铲之战 S20**（棱彩音乐盛典，资料库 `19.19.2` / mode 19）。两套游戏独立平衡，数据不可互套。
- 移除 13 个云顶脚本：`fetch_tft_meta.py`、`fetch_detail.py`、`fetch_multi_sources.py`、`fetch_codex.py`、`build_cards.py`、`make_card_images.py`、`make_foreign_images.py`、`make_hot_comp_image.py`、`make_lolchess_images.py`、`make_multi_report.py`、`merge_foreign_rank.py`、`render_all.py`、`test_rank_sources.py`。
- 入口从 `tft.py` 换成 `jcc.py`，命令变为 `status / refresh / winrate / list / crosscheck / compare`。
- 渲染引擎抽出独立模块 `jcc_render.py`（CSS + page/shoot/trim/render_png），后续阵容图直接复用。
- 清理 `.gitignore` 里的云顶路径，补上 `_probe/`、`.chrome-prof/`。

### 新增数据源

- **jccvvvip** `jccvvvip.com`：44 套阵容（30 套社区统计 + 14 套精选攻略），其中 22 套带阵容码，可直接游戏内导入。抓取脚本 `fetch_vvvip.py`，纯 HTTP 解析页面里的 `window.__RQ_STATE__`，不受接口限流影响。注意其统计是对 dataj 的二次整理，只取阵容码与打法标签。
- **datatft 统计转正**：此前只存快照未参与流程，现作为第二统计源接入，提供 94 弈子 / 108 羁绊 / 145 装备 / 305 星级组合、23.5 万局的统计。

### 交叉校验

- 新增 `jcc_crosscheck.py`：把 datatft 与 dataj 的弈子统计逐一对齐（共 93 个），输出 `crosscheck_report.md`。
  当前偏差：前四率平均 3.2pp（最大 15.5pp）、登顶率平均 1.6pp（最大 3.3pp）、平均名次 0.12。偏差在 3pp 量级，两源口径接近。
- 修掉两个会造假的坑：dataj 把同一英雄拆多条（娑娜 570/113/33/1 局），按名字覆盖会取到 1 局那条，得出「前四率 100%」；现改为按样本量加权合并。datatft 的 key 拼写与官方不一致（`DA_Seraphine19_Indie` 对 `DA_SeraphineIndie19`、`DA_19_Ahri` 前后缀写反），映射集中到 `DT_ALIAS_NAME`。

## 2026-12-11 · 国服名称核验、前四率榜与外服对照

### 榜单

- 新增前四率榜。运行 `python tft.py winrate --sort top4` 可生成独立图片。登顶率榜和前四率榜都展示样本数、实测比率和 Wilson 95% 置信下界，按下界排序。前四次数大于样本数的阵容不进入前四率榜。
- 两个外服对照来源都按实际棋子 ID 匹配。tactics.tools 的棋子集合交并比门槛为 60%，TFT Codex 为 70%。来源提供核心棋子时一并核对主 C，最佳匹配并列时留空。各站的样本量分开显示。

### 数据源与国服名称

- 接入 TFT Codex 钻石及以上七日阵容榜，展示补丁、统计窗口及各阵容样本数。包内快照含 22 套阵容、83 个不同棋子，已逐项核对国服棋子名称。运行 `python tft.py codex` 可直接查看，`python fetch_codex.py` 可单独刷新。
- 外服棋子、羁绊和装备按游戏 ID 查国服图鉴。LoLCHESS 强化符文先从站点键查游戏 ID，再查官方中文名。本次 41 套攻略用到的 56 个不同符文全部核实，包括容易混淆的「杖之工匠」和「杖之工匠 II」。无法核实的条目标为待核实或省略。
- README 补充五个来源的适用范围和统计限制。国服榜采用腾讯样本，tactics.tools 与 TFT Codex 用于外服对照，LoLCHESS 提供攻略，Riot Data Dragon 补充静态资料。

### 更新方法

解压 ZIP，把 `tft-s19-cards` 目录内的文件复制到原项目目录。首次使用请先运行 `python -m pip install -r requirements.txt`。国服榜需要本地国服详情，运行 `python fetch_detail.py 35` 即可获取。出图需要 Chrome 或 Edge。

## 2026-12-10 · 阵容查询与出图更新

### 阵容查询与榜单

- 首次解压即可用 `python tft.py list --foreign` 查看包内的外服阵容。已有国服详情时，双服查询只整理一次国服数据。
- 胜率榜的外服匹配数现在只统计实际上榜的阵容。样本门槛过高时，提示会给出当前最大样本数，方便调整 `--min`。
- 热门图按请求的套数分配国服与外服名额，`hot --n 1` 可生成单套热门图。

### 数据刷新与出图

- 抓取子脚本失败时，命令行返回失败状态，每日任务也会记录失败。国服接口返回空榜或数据全部被过滤时，会保留上次有效的国服详情。
- 胜率榜、热门图、阵容详情和效果卡分别在独立临时目录中生成，截图与裁边均成功后才替换目标 PNG。
- 裁边改用 Pillow 批量处理像素，沿用原有的背景阈值与底部留白。30 组测试图的输出与旧版逐像素一致。在本机的一张 1640 × 3000 测试图上，单次裁边从 0.485 秒降至 0.033 秒。

### 安装与更新

下载并解压本版 ZIP。已有安装可将包内文件复制到原项目目录，保留本地国服详情、日志和已生成图片。首次使用需安装 Python 3.10 或以上版本及 Pillow，出图还需要 Chrome 或 Edge。

```bash
python -m pip install -r requirements.txt
python fetch_detail.py 35
python tft.py winrate
```
