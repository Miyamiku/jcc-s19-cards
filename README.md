# 金铲铲之战 S19 阵容数据工具

抓取金铲铲之战国服的阵容与统计，生成胜率榜一图流，并对多个数据源做交叉校验。

当前赛季：**S19 棱彩音乐盛典**，资料库版本 `19.19.2`（mode 19）。

> 赛季号跟**版本号**走（云顶编号）。腾讯在 `versiondataconfig.js` 里把这一套写作 `S20`，
> 与云顶的 `2026.S19 / 16.24` 是同一套内容、编号差一位，换算集中在 `jcc_season.py`：
> 展示层统一 `S19`，原始号另存 `season_official`，抓取用的 URL 仍用配置原文（`m20/11/19`、`19.19.2-S20`）。

> 金铲铲与云顶之弈是**两套独立平衡**，棋子数值、装备、海克斯都可能不同，数据不能互相套用。
> 本项目只做金铲铲国服，无外服数据。

## 快速开始

```bash
python -m pip install -r requirements.txt

python jcc.py status          # 看各数据源状态
python jcc.py refresh         # 抓全部数据源（联网，约 1~3 分钟）
python jcc.py winrate         # 生成胜率榜一图流
```

出图与资料库抓取需要本机装有 Chrome 或 Edge：截图靠无头浏览器，官方资料库不用，但 datatft 的阵容榜要渲染（当前该源已接不通，见「已知限制」）。

## 数据源

全部为国服，无需登录、无需付费。

| 源 | 提供什么 | 性质 |
|---|---|---|
| **腾讯官方阵容库** `jkzlkauto` | 42 套官方阵容：S/A 评级、站位、装备、海克斯、三星需求、变阵、阵容码 | 官方一手，静态 JSON |
| **腾讯官方资料库** `jkzlk/js` | 104 个棋子（487 条含星级）、49 个羁绊（108 条含档位）、装备 172、海克斯 351、任务 32，含全部图标 | 官方一手，静态 JSON |
| **dataj** `www.dataj.cc` | 30 套阵容 + 110 弈子统计，带真实样本量、三星星率、推荐装备 | 第三方统计，**主统计源** |
| **datatft** `jcc.datatft.com` | 94 弈子 / 108 羁绊 / 145 装备 / 305 星级组合统计，23.5 万局 | 第三方统计，**第二统计源** |
| **jccvvvip** `jccvvvip.com` | 44 套阵容，含 22 套阵容码 + 打法标签 + AI 审阅 | 二次整理，仅取阵容码与打法 |

口径说明：

- **榜单排序只用 dataj**。样本门槛默认 150 局，按登顶率的 Wilson 95% 置信下界排序，避免小样本虚高。
- **datatft 用于交叉校验**。它和 dataj 的弈子统计可以逐一对齐（见 `crosscheck_report.md`）：
  两边共有 93 个弈子，前四率平均偏差 3.2pp、登顶率平均偏差 1.6pp、平均名次偏差 0.12。
  偏差在 3pp 量级，说明两个源口径接近，结论可互相印证。
- **jccvvvip 不作统计口径**。它的 `community-statistics` 条目 `sourceUrl` 指向 dataj 原始页，
  属于二次搬运，只用来拿阵容码（游戏内一键导入）和打法标签。

排除的站点：`jcc-bigdata.cn`、`jin-chan-datajia.cn` 等一批 SEO 站，同一份「数据」在不同页自相矛盾；
`maomitft.com` 的金铲铲页只有空壳；掌上英雄联盟按要求不使用。

## 命令

```bash
python jcc.py status              # 各源数据时间、规模、图片状态
python jcc.py refresh             # 抓全部源 + 双源校验
python jcc.py refresh --images    # 抓完顺便出图
python jcc.py winrate --min 300   # 生成胜率榜，可调样本门槛
python jcc.py list                # 列出已入库阵容
python jcc.py crosscheck          # 只跑双源交叉校验
python jcc.py compare             # 云顶 vs 金铲铲 棋子属性差异
```

## 单源抓取

```bash
python fetch_jcc.py               # 官方阵容库 + 资料库 + datatft 静态包
python fetch_jcc.py --check       # 只看当前版本号，不写文件
python fetch_dataj.py             # dataj 阵容榜 + 弈子统计（纯 HTTP）
python fetch_jcc_comps.py         # datatft 静态包（阵容榜已接不通，只更新 h5data）
python fetch_vvvip.py             # jccvvvip 阵容码（纯 HTTP）
```

## 每日自动抓取

```bash
python daily_fetch.py --once      # 立即跑一次（供计划任务调用）
python daily_fetch.py --install   # 注册 Windows 计划任务 JCC-DailyFetch（每天 12:00）
python daily_fetch.py --status    # 查看计划任务状态
python daily_fetch.py --uninstall # 移除计划任务
```

`--install` 走 PowerShell 的 `Register-ScheduledTask`，比 `schtasks.exe` 更容易通过安全策略。
日志写在 `daily_fetch.log`，追加。

## 关键坑位

**金铲铲 chess.js 是按星级存的。** `data` 是 dict 不是 list，同一棋子有 1 星 `11550` / 2 星 `21550` /
3 星 `31550` / 4 星 `41550` 等多条记录。取错一条会得到 3 倍血量这类离谱值。正确做法是按阵容里出现的
正式 ID 对齐，或者按 1 星基准归并。

**dataj 会把同一英雄拆成多条。** 例如娑娜有 570 / 113 / 33 / 1 局几条记录。直接按名字覆盖会取到只
1 局那条，于是出现「前四率 100%」这种假值。必须按样本量加权合并。

**datatft 的阵容榜接不通（2026-12 起）。** 弈子统计走 `api.datatft.com/data/explore`（匿名 POST
即可，23.5 万局）；阵容榜页 `/comps` 已改为「签名接口 + 空壳 SPA」，无头 Chrome 渲染出的 DOM 里
没有 `comp-component` 卡片，说明数据来自带 nonce/signature 的私有接口。`fetch_jcc_comps.py` 因此
仍然只负责更新静态包 `h5data.json`，阵容榜在 `jcc.py status` 里标为「未接入」。榜单口径只认 dataj。

**赛季号差一位，别被配置误导。** 云顶 `chess.js` 头写 `2026.S19`、金铲铲配置写 `S20`，两者是同一套内容
（音乐盛典）。证据：云顶 101 个棋子与配置 `S20` 的名单重合 91 个，与配置 `S19`（英雄联盟传奇）只重 61；
差异全是乐器/偶像单位的本地化名（尤克里里 ↔ 小提琴、炼狱偶像 ↔ 地狱偶像）。
`jcc_season.py` 负责换算（`display_season` / `current_season`），`jcc_compare.py` 把两边赛季归一后再判定
是否同步，归一后不一致就直接拒绝比较，避免拿两个赛季的数值硬比。

**一对一比较要带「形态」。** 金铲铲把同一棋子拆成「阿卡丽(K/DA)」「阿卡丽(真实伤害)」两条，
云顶用 `raceIds` 区分。只按名字比会把变体算成「仅一侧有」，按 (归一化名, 形态) 配对才准。
另外 0 费单位（克隆体、乐器、召唤物）不是正式棋子，`species/class = -1` 的一律排除。

**名称写法不统一。** dataj 写「烈娜塔戈拉斯克 / 阿卡丽」，官方写「烈娜塔·戈拉斯克 / 阿卡丽(真实伤害)」；
datatft 的 key 还有 `DA_Seraphine19_Indie`（官方写作 `DA_SeraphineIndie19`）和 `DA_19_Ahri` 两种拼错。
所有名称映射集中在 `jcc_crosscheck.py` 的 `DT_ALIAS_NAME` / `NAME_ALIAS`，改这里就够。

**官方阵容匹配要先命中主 C。** 只用棋子集合的 Jaccard 相似度会让爵士系几套阵容互相错配，
必须先确认主 C 名字出现在官方阵容名里。

## 文件结构

```
jcc.py                    统一入口（status / refresh / winrate / list / crosscheck / compare）
fetch_jcc.py              腾讯官方阵容库 + 资料库 + datatft 静态包
fetch_dataj.py            dataj 阵容榜 + 弈子统计
fetch_jcc_comps.py        datatft 阵容榜（无头 Chrome）
fetch_vvvip.py            jccvvvip 阵容码与打法
jcc_crosscheck.py         datatft × dataj 弈子交叉校验
jcc_compare.py            云顶 vs 金铲铲 棋子属性差异
make_jcc_winrate.py       胜率榜一图流渲染
jcc_render.py             HTML → PNG 渲染（无头 Chrome + 自动裁边）
jcc_season.py             赛季号换算（配置 S20 ↔ 云顶 S19）
daily_fetch.py            每日定时抓取
chess.js                  云顶 S19 棋子属性（仅属性对比用，其余云顶文件已清）
sources/jcc/              全部数据快照
```

## 已知限制

- **datatft 阵容榜接不通**。站点 `/comps` 改成签名接口后，无头浏览器渲染出的是空壳页（DOM 1 MB
  但没有卡片节点），脚本会明确报「未解析出阵容卡片」并提前退出，不再白跑一轮重试；静态包
  `h5data.json` 仍然会先更新。弈子统计（`datatft_explore.json`）不受影响。
- **jccvvvip 的统计数字不能直接用**。它和 dataj 同一套原始数据，但展示口径不同
  （例如琴女17，jccvvvip 记 3297 样本 / 82.4% 前四，dataj 记 436 样本 / 54.8%），
  只能取阵容码和打法标签。
- **官方资料库的装备/海克斯只到资料层面**，没有胜率，想看装备胜率要用 datatft 的 `equips` 统计。
