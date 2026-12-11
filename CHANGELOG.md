# 更新日志

## 2026-12-11 · 分享文案与详情图细节

- 分享文案标题不再出现双层括号：官方阵容名本身带 `【】` 时直接复用，并统一用「｜」分隔
  平台名（`【离子火花-金克丝】7离子火花2主唱2音乐制作人 ｜ 金铲铲之战`）。

## 2026-12-11 · 仓库更名为 jcc-s19

- 仓库地址改为 `https://github.com/Miyamiku/jcc-s19`（原 `tft-s19-cards`，旧名容易被读成「只有卡牌数据」，
  实际是全量抓取 + 出图工具）。代码与历史全部保留，commit 不变。
- README 的推送排障补上**绕代理直连**一条：本次 `git push` 反复 `CONNECT tunnel failed, response 502`，
  检查发现 `http_proxy=127.0.0.1:59013` 的隧道撑不住 7 MB 数据，`env -u http_proxy ... git push` 一次过。
  这比反复重试代理可靠得多，因此写进文档。

## 2026-12-11 · 收尾排查：换季/换机器会出问题的地方

- **计划任务不再绑死集成环境的解释器**。原先 `--install` 直接用 `sys.executable`，在 Windows 上
  常常是 IDE / 集成环境自带的 Python（本机就落在 `.workbuddy\binaries\...` 里），环境升级或卸载后
  任务静默失效。现在优先 `py -3` 启动器，其次 PATH 里非 WindowsApps 存根的解释器，都没有才退回
  当前解释器并明确警告。`--status` 会校验绑定路径是否还存在，不在了直接提示重跑 `--install`；
  `--status` 里的 `267011 / 0x41303` 也翻译成「从未运行过」。
- **静态包键名不再写死赛季号**。`heros19 / races19 / jobs19` 下季会变成 20，写死就静默取到空字典。
  改为按前缀取、优先赛季号最大的键；一个都没取到时抛错且不落盘，避免覆盖旧快照。
- **不再抓两个空文件**。`goop.js` / `card.js` 本季 `data` 为空（0 条目），抓下来只是占位，
  已从 `STATIC_FILES` 移除。
- **`status` 的时间与口径修正**：datatft 快照原先不显示时间（字段名是 `_fetched`，代码读的是
  `fetched`），现在缺失时用文件修改时间兜底；快照来自旧版本、`stats_fresh=false` 时标注
  「沿用快照，接口被拒」；静态包显示实际键名（`heros19 / races19`）。
- **产物统一目录**：`comp_diff.json` 从根目录移到 `sources/jcc/`，与其它快照放一起。
- **榜单小字**：`数据 S` 改成 `dataj S`，一眼看出是两个来源的评级（`dataj S / 官方 A`）。
- 文档里的「42 套官方阵容」改成「40+ 套」——这个数字随版本增删，写死会过期。

## 2026-12-11 · 抓取逻辑全部写进程序，可移植（去掉浏览器与「我这台机器」的依赖）

起因：之前 datatft 统计取不到时我说「等限流解除、明天 12:00 任务会拿到新数据」，这个说法依赖
本机环境和我的会话，别人 clone 下来跑不通。现在把取数彻底做成程序自身的功能。

- **新增 `netutil.py`**：统一 HTTP 层。退避重试（1.2/2.4/4.8s + 抖动）、按域名限速、把
  「临时故障」与「对方明确拒绝」区分开（4xx/`success:false` 不重试，避免越试越被封）。
  四个抓取脚本原先各写一份 `urlopen`，现全部改为调用它。
- **新增 `datatft.py`**：datatft 统计取数独立成模块，失败抛 `SourceUnavailable`，绝不返回空壳。
  明确结论：该接口按 IP 拒人，且**无头浏览器同样拿不到**（Chrome 渲染 `/comps`、`/units` 得 1 MB
  空壳 DOM，零卡片），所以不把 Chrome 变成抓取的前置依赖。可用 `DATATFT_COOKIE` / `DATATFT_TOKEN`
  环境变量带上登录态或 token，仓库不存凭据。
- **`fetch_jcc_comps.py` → `fetch_h5data.py`**：只取 CDN 上的 `h5-data-cn-*.json` 静态包（纯 HTTP），
  删掉阵容榜 DOM 解析与 Chrome 相关代码——那条路本来就走不通。
- **新增 `doctor.py` / `python jcc.py doctor`**：逐源实探（版本配置、官方阵容库、官方资料库、dataj、
  datatft、静态包、jccvvvip、无头浏览器），给出耗时与「可用 / 受限 / 失败」。只读不写，15 秒左右。
  换机器、换网络、别人 clone 后先跑这一条就能定位问题。
- **交叉校验支持单源降级**：datatft 快照缺失时不再 `KeyError` 崩掉，改为「单源（dataj）」并写出说明；
  `jcc.py status` 同步显示「单源（dataj），datatft 快照缺失」。
- README 补「换机器怎么跑」（依赖表、Chrome 只用于出图、cron 替代计划任务）。

## 2026-12-11 · 赛季号改为跟版本号走（S20 → S19）

- **对外标签统一为 S19**。腾讯 `versiondataconfig.js` 把当前这套写作 `S20`（19.19.2 / mode 19），
  但云顶 `chess.js` 的 `2026.S19 / 16.24` 与它同源：云顶 101 个棋子与配置 `S20` 名单重合 **91**，
  与配置 `S19`（英雄联盟传奇）只重 **61**，差异全是乐器/偶像单位的本地化名
  （尤克里里 ↔ 小提琴、炼狱偶像 ↔ 地狱偶像）。即**同一套内容、编号差一位**，按用户要求跟版本号走。
- 新增 `jcc_season.py` 集中换算：`display_season()`（配置号 → 展示号）、`current_season()`（读 meta）。
  `meta.json` 现在同时存 `season`（S19，展示）与 `season_official`（S20，配置原文）；
  抓取 URL 仍用配置原文（`lineupJson/m20/11/19`、`js/19/19.19.2-S20`），不能跟着标签改。
- `jcc_compare.py` 不再用硬编码 `SEASON_MAP`，改成两边归一后比较；归一后不一致直接拒绝数值对比。
- 产出改名 `金铲铲胜率榜_S19.png`；图内标题与副标题写明「赛季 S19 棱彩音乐盛典 v19.19.2
  （跟云顶版本号；金铲铲配置原文写作 S20，两套编号差一位）」。

## 2026-12-11 · 全量自检与修复

- **属性对比的匹配逻辑重写**（`jcc_compare.py`）。原来只按名字比，把 12 个被拆成变体的棋子算成「仅一侧有」：
  金铲铲写「阿卡丽(K/DA)」「阿卡丽(真实伤害)」，云顶写 `raceIds`；「塔莉娅 / 塔莉垭」还有一个错字。
  现按 **(归一化名, 形态)** 配对，形态从括号标记和 `raceIds` 两端对齐，结果从「91 同名 / 8 差异 / 23 条单侧噪点」
  变成 **94 同名 / 6 差异 / 0 条单侧**。0 费单位（克隆体、乐器、召唤物，`species/class = -1`）全部排除。
- 补上赛季映射：云顶 `2026.S19` ↔ 金铲铲 `S20`（同一套音乐盛典，编号差一位；后统一改称 S19，见上条）。映射不上时直接拒绝比较，
  不再只按文件时间判断「版本同步」。
- 无蓝条棋子的写法差异（云顶 4/4、金铲铲 0/0）不再报成属性差异 —— 史密奇、烬两条假阳性消失。
- **抓取失败不再覆盖旧快照**。datatft 限流时接口返回 `{"success":false,"message":"系统异常…"}`，
  旧代码会把 `datatft_explore.json` 写成只有元信息的空壳，导致 `jcc.py crosscheck` 直接 `KeyError: 'units'`。
  现在先校验 `units` 非空再落盘，失败则沿用上一份快照并在日志里说明原因。
- `fetch_jcc_comps.py`：静态包改为**先下载先落盘**，阵容榜抓不到也保住 `h5data.json`；
  卡片解析为空时明确报「站点结构已变更」，不再空转三轮重试。静态包键名换成当前站点的 `heros19 / races19 / jobs19`。
- 出图不再漏临时目录：Chrome profile 改为固定目录 `.render-prof/`（已加 `.gitignore`），
  单次渲染只剩 html + png 两个临时文件，渲染后项目里没有 `tmp*` 残留（此前每次泄漏 13 MB）。
- `jcc.py status` 不再误导：棋子/羁绊按去重计数（104 个棋子、49 个羁绊），
  datatft 阵容榜明确标「未接入」而不是笼统的「缺失」。
- 胜率榜：主名仍用官方阵容名，名字与统计源不一致时补小字「站点 XXX」便于回查；
  修正文档与图上口径说明（样本门槛 150、按登顶率 Wilson 下界排序、官方匹配为「主 C 名 + Jaccard ≥ 55%」）。
- `refresh` 把交叉校验与出图的失败也计入结果，`daily_fetch.py --once` 失败时返回非零退出码。
- 注册 Windows 计划任务 `JCC-DailyFetch`（每天 12:00），已实测跑通一轮。
- 清掉根目录最后 5 个云顶文件（`race.js`、`job.js`、`hex.js`、`equip.js`、`versionconfig.json`），
  只保留属性对比要用的 `chess.js`。

## 2026-12-11 · 转为金铲铲专用，移除云顶遗留，新增两个数据源

### 项目转向

- 从云顶之弈 S19 转为**金铲铲之战**（棱彩音乐盛典，资料库 `19.19.2` / mode 19；配置写 S20，现统一标 S19）。两套游戏独立平衡，数据不可互套。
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
