#!/usr/bin/env python3
"""每日定时抓取：每天 12:00 重新抓取全部数据源并重出图片。

用法：
  python daily_fetch.py              前台常驻，每天 12:00 执行
  python daily_fetch.py --once       立即执行一次后退出（配合系统计划任务用）
  python daily_fetch.py --time 09:30 指定每天执行时刻
  python daily_fetch.py --install    注册为 Windows 计划任务（开机自启，无需常驻）
  python daily_fetch.py --uninstall  移除 Windows 计划任务
  python daily_fetch.py --status     查看计划任务状态

设计取舍：
  --install 用 Windows 任务计划程序注册，比进程常驻更稳——关机重启后不需要
  手动拉起，也不会因为终端关掉而停止。--once 供计划任务调用。
  前台常驻模式仅在没有计划任务权限时使用。

日志：daily_fetch.log（追加，记录每次抓取结果与异常）
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

BASE = Path(__file__).resolve().parent
LOG = BASE / "daily_fetch.log"
TASK_NAME = "JCC-DailyFetch"

sys.path.insert(0, str(BASE))


def log(msg: str) -> None:
    line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def run_once() -> bool:
    """执行一次完整抓取 + 出图。返回是否成功。"""
    import jcc

    log("开始每日抓取")
    try:
        code = jcc.cmd_refresh(argparse.Namespace(images=True, min=150))
    except Exception as exc:
        log(f"!! 抓取异常: {exc!r}")
        return False
    if code != 0:
        log("部分必需数据源失败（详见上面的步骤输出）；已用现有快照继续")

    # 汇报结果
    try:
        import json
        meta = BASE / "sources" / "jcc" / "meta.json"
        dj = BASE / "sources" / "jcc" / "dataj_comps.json"
        if meta.exists() and dj.exists():
            m = json.loads(meta.read_text(encoding="utf-8"))
            d = json.loads(dj.read_text(encoding="utf-8"))
            rows = d.get("comps") or []
            log(f"金铲铲 {m.get('season')} v{m.get('version')}："
                f"dataj {len(rows)} 套 / 样本 {sum(c.get('samples') or 0 for c in rows):,} 局")
        dt = BASE / "sources" / "jcc" / "datatft_explore.json"
        if dt.exists():
            stamp = json.loads(dt.read_text(encoding="utf-8")).get("_fetched")
            if stamp:
                age = (datetime.now() - datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S")).days
                if age >= 2:
                    log(f"!! datatft 统计已 {age} 天没更新（接口限流），交叉校验用的是旧快照")
    except Exception as exc:
        log(f"读取结果失败: {exc!r}")

    log("每日抓取完成")
    # 有必需源失败时返回 False：计划任务里能看到非零结果，不至于静默失败
    return code == 0


# ------------------------------------------------------------------ 常驻模式

def next_run(hour: int, minute: int) -> datetime:
    now = datetime.now()
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return target


def serve(hour: int, minute: int) -> None:
    log(f"定时服务启动，每天 {hour:02d}:{minute:02d} 执行")
    while True:
        nxt = next_run(hour, minute)
        wait = (nxt - datetime.now()).total_seconds()
        log(f"下次执行: {nxt:%Y-%m-%d %H:%M}（{wait / 3600:.1f} 小时后）")
        time.sleep(max(0, wait))
        run_once()
        time.sleep(60)  # 避免同一分钟内重复触发


# ------------------------------------------------------------------ 计划任务

def _ps(script: str) -> subprocess.CompletedProcess:
    """通过 PowerShell 调用计划任务 cmdlet（schtasks.exe 常被安全策略拦截）。"""
    return subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True, text=True)


def pick_python() -> tuple[str, list[str]]:
    """挑一个「跟本仓库无关」的 Python 解释器。

    直接用 sys.executable 在 Windows 上常常落在集成环境自带的解释器里
    （例如 WorkBuddy / VS Code 的内置 Python），那样计划任务就绑死在这个
    环境上：环境升级或卸载后任务静默失效，换台机器更是完全跑不起来。
    这里优先用系统级解释器，找不到才退回当前解释器，并明确告知。
    """
    if sys.platform != "win32":
        return sys.executable, []

    def _bad(path: str) -> bool:
        p = path.lower().replace("/", "\\")
        # WindowsApps 里的是应用商店存根，运行会弹商店
        return ".workbuddy" in p or "windowsapps" in p or "\\temp\\" in p

    # 1) py 启动器：Windows 官方安装包默认装，路径稳定在 C:\Windows
    launcher = shutil.which("py")
    if launcher and not _bad(launcher):
        try:
            r = subprocess.run([launcher, "-3", "-c", "import sys;print(sys.version_info[0])"],
                               capture_output=True, text=True, timeout=20)
            if r.returncode == 0 and r.stdout.strip() == "3":
                return launcher, ["-3"]
        except (OSError, subprocess.SubprocessError):
            pass

    # 2) PATH 里的 python.exe，排除存根与集成环境
    for name in ("python", "python3"):
        found = shutil.which(name)
        if found and not _bad(found):
            return found, []

    # 3) 实在没有：用当前解释器，但要提示风险
    log(f"!! 没找到系统级 Python，计划任务将绑定当前解释器：{sys.executable}")
    log("   这个路径若随集成环境变化，任务会静默失效；建议装一个独立 Python 后重跑 --install")
    return sys.executable, []


def install(hour: int, minute: int) -> bool:
    """注册为 Windows 计划任务：每天定时执行，登录时自动可用。"""
    if sys.platform != "win32":
        log("!! 当前系统不是 Windows，没有计划任务；请用 cron：")
        log(f"   0 {hour} * * * cd {BASE} && {sys.executable} daily_fetch.py --once >> daily_fetch.log 2>&1")
        return False

    py, prefix = pick_python()
    script = BASE / "daily_fetch.py"
    arg = " ".join([*prefix, f'"{script}"', "--once"])
    action = (f'$a = New-ScheduledTaskAction -Execute "{py}" '
              f'-Argument \'{arg}\' -WorkingDirectory "{BASE}"; ')
    trigger = (f'$t = New-ScheduledTaskTrigger -Daily -At '
               f'"{hour:02d}:{minute:02d}"; ')
    settings = ('$s = New-ScheduledTaskSettingsSet -StartWhenAvailable '
                '-DontStopIfGoingOnBatteries -AllowStartIfOnBatteries; ')
    register = (f'Register-ScheduledTask -TaskName "{TASK_NAME}" '
                f'-Action $a -Trigger $t -Settings $s -Force | Out-Null')
    r = _ps(action + trigger + settings + register)
    if r.returncode != 0 or "错误" in r.stderr or "Error" in r.stderr:
        log(f"!! 注册失败: {(r.stderr or r.stdout).strip()}")
        return False
    log(f"已注册计划任务 {TASK_NAME}，每天 {hour:02d}:{minute:02d} 执行")
    log(f"解释器：{py} {' '.join(prefix)}".rstrip())
    log("电脑开机即可自动运行，无需保持终端打开")
    return True


def uninstall() -> bool:
    r = _ps(f'Unregister-ScheduledTask -TaskName "{TASK_NAME}" '
            f'-Confirm:$false -ErrorAction Stop')
    if r.returncode != 0:
        log(f"!! 移除失败: {(r.stderr or r.stdout).strip()}")
        return False
    log(f"已移除计划任务 {TASK_NAME}")
    return True


def task_status() -> None:
    if sys.platform != "win32":
        print("当前系统不是 Windows，请用 cron 定时（见 README）")
        return
    r = _ps(f'$t = Get-ScheduledTask -TaskName "{TASK_NAME}" -ErrorAction Stop; '
            f'$i = Get-ScheduledTaskInfo -TaskName "{TASK_NAME}"; '
            f'"状态: " + $t.State; '
            f'"下次运行: " + $i.NextRunTime; '
            f'"上次运行: " + $i.LastRunTime; '
            f'"上次结果: " + $i.LastTaskResult; '
            f'"执行: " + $t.Actions[0].Execute + " " + $t.Actions[0].Arguments')
    if r.returncode != 0 or not r.stdout.strip():
        print(f"计划任务 {TASK_NAME} 未注册")
        return
    text = r.stdout.strip()
    # 0x41303 = 从未运行过；直接显示十六进制没人看得懂
    if "267011" in text or "0x41303" in text:
        text = (text.replace("上次结果: 267011", "上次结果: 从未运行过（0x41303）")
                    .replace("上次结果: 0x41303", "上次结果: 从未运行过（0x41303）"))
        text = text.replace("上次运行: 1999/11/30 0:00:00", "上次运行: —")
        text = text.replace("上次运行: 11/30/1999 00:00:00", "上次运行: —")
    print(text)

    # 任务绑定的解释器可能随集成环境升级而消失，这种「任务还在但跑不起来」
    # 只能靠这里主动检查，否则要等到某天发现数据没更新才察觉。
    for line in text.splitlines():
        if line.startswith("执行: "):
            exe = line[len("执行: "):].split('"')[0].strip()
            if exe and not Path(exe).exists():
                print(f"\n!! 任务绑定的解释器已不存在：{exe}")
                print("   跑一次 python daily_fetch.py --install 重新注册即可修复")


def main() -> None:
    args = sys.argv[1:]

    hour, minute = 12, 0
    if "--time" in args:
        i = args.index("--time")
        if i + 1 < len(args) and ":" in args[i + 1]:
            try:
                h, m = args[i + 1].split(":")
                hour, minute = int(h), int(m)
            except ValueError:
                print("时间格式应为 HH:MM，例如 --time 12:00")
                return
        else:
            print("时间格式应为 HH:MM，例如 --time 12:00")
            return

    if "--once" in args:
        sys.exit(0 if run_once() else 1)
    if "--install" in args:
        sys.exit(0 if install(hour, minute) else 1)
    if "--uninstall" in args:
        sys.exit(0 if uninstall() else 1)
    if "--status" in args:
        task_status()
        return

    print(__doc__)
    print("提示: 推荐用 --install 注册为 Windows 计划任务，比常驻更稳。")
    print("      直接回车开始常驻模式，Ctrl+C 退出。")
    try:
        input()
    except (EOFError, KeyboardInterrupt):
        return
    serve(hour, minute)


if __name__ == "__main__":
    main()
