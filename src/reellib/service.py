import os
import plistlib
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time as clock
from pathlib import Path
from xml.sax.saxutils import escape

from . import system
from .db import DATA, ROOT

PORT = 8420
JOB, SITE, ALARM, IMPORT = "savedddd-daily", "savedddd-website", "savedddd-wake", "savedddd-import"
WAKE = DATA / "wake.json"
ABOUT = {JOB: "savedddd: daily update", SITE: "savedddd: website and MCP server", IMPORT: "savedddd: import"}
PROGRAM = Path(sys.executable).with_name("savedddd.exe" if system.WINDOWS else "savedddd")


def _web(lan: bool) -> list[str]:
    return ["web", "--port", str(PORT), "--host", "0.0.0.0" if lan else "127.0.0.1"]


def _must(*args: str, tries: int = 1) -> None:
    for left in reversed(range(tries)):
        done = system.call(*args)
        if not done.returncode:
            return
        if left:
            clock.sleep(1)
    raise SystemExit(f"{' '.join(args[:3])} failed: {(done.stderr or done.stdout).strip()}")


def _website(up: bool, seconds: float) -> bool:
    end = clock.monotonic() + seconds
    while True:
        try:
            socket.create_connection(("127.0.0.1", PORT), timeout=3).close()
            answers = True
        except OSError:
            answers = False
        if answers == up:
            return True
        if clock.monotonic() > end:
            return False
        clock.sleep(0.3)


def _path() -> str:
    found = [str(Path(system.claude()).parent)] if system.claude() else []
    return ":".join(dict.fromkeys([*found, "/usr/local/bin", "/usr/bin", "/bin"]))


def _safe(value) -> str:
    return str(value).replace("%", "%%")


def _service() -> str:
    return f'WorkingDirectory={_safe(ROOT)}\nEnvironment="PATH={_safe(_path())}" "REELLIB_HOME={_safe(ROOT)}"\n'


def _keep_awake() -> str:
    return ('systemd-inhibit --what=sleep:idle --who=savedddd --why="Downloading and tagging posts" --mode=block '
            if shutil.which("systemd-inhibit") else "")


def import_unit() -> str:
    return f"""[Unit]
Description={ABOUT[IMPORT]}
StartLimitIntervalSec=1h
StartLimitBurst=4

[Service]
{_service()}ExecStart={_keep_awake()}"{_safe(PROGRAM)}" run --job
Nice=10
Restart=on-failure
RestartSec=2min

[Install]
WantedBy=default.target
"""


def units(time: str, lan: bool) -> dict[str, str]:
    return {
        f"{JOB}.service": f"""[Unit]
Description={ABOUT[JOB]}
StartLimitIntervalSec=1h
StartLimitBurst=4

[Service]
Type=oneshot
{_service()}ExecStart={_keep_awake()}"{_safe(PROGRAM)}" daily
Nice=10
TimeoutStartSec=infinity
Restart=on-failure
RestartSec=2min
""",
        f"{JOB}.timer": f"""[Unit]
Description={ABOUT[JOB]}

[Timer]
OnCalendar=*-*-* {time}
Persistent=true

[Install]
WantedBy=timers.target
""",
        f"{SITE}.service": f"""[Unit]
Description={ABOUT[SITE]}

[Service]
{_service()}ExecStart="{_safe(PROGRAM)}" {" ".join(_web(lan))}
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
""",
    }


def _unit_dir() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd/user"


def _start_linux(time: str, lan: bool, daily: bool) -> None:
    folder = _unit_dir()
    folder.mkdir(parents=True, exist_ok=True)
    if not daily:
        system.call("systemctl", "--user", "disable", "--now", f"{JOB}.timer")
    for name, text in units(time, lan).items():
        (folder / name).unlink(missing_ok=True)
        if daily or not name.startswith(JOB):
            (folder / name).write_text(text, encoding="utf-8")
    wanted = [f"{JOB}.timer", f"{SITE}.service"] if daily else [f"{SITE}.service"]
    _must("systemctl", "--user", "daemon-reload")
    _must("systemctl", "--user", "enable", *wanted)
    _must("systemctl", "--user", "restart", *wanted)
    if system.call("loginctl", "enable-linger").returncode:
        print("To keep both running while you are logged out, run: sudo loginctl enable-linger $USER")


def _stop_linux() -> None:
    system.call("systemctl", "--user", "disable", "--now", f"{JOB}.timer", f"{SITE}.service")
    for name in units("12:00", False):
        (_unit_dir() / name).unlink(missing_ok=True)
    _must("systemctl", "--user", "daemon-reload")


def _agent(name: str) -> dict:
    log = str(DATA / "logs" / f"{name}.log")
    return {
        "Label": name,
        "WorkingDirectory": str(ROOT),
        "EnvironmentVariables": {"PATH": _path() + ":/usr/sbin:/sbin", "REELLIB_HOME": str(ROOT)},
        "StandardOutPath": log,
        "StandardErrorPath": log,
        "RunAtLoad": True,
    }


def import_agent() -> dict:
    return _agent(IMPORT) | {"ProgramArguments": ["/usr/bin/caffeinate", "-i", str(PROGRAM), "run", "--job"], "Nice": 10}


def agents(time: str, lan: bool) -> dict[str, dict]:
    hour, minute = map(int, time.split(":"))
    return {
        JOB: _agent(JOB) | {"ProgramArguments": ["/usr/bin/caffeinate", "-i", str(PROGRAM), "daily", "--if-due", time],
                            "StartCalendarInterval": {"Hour": hour, "Minute": minute}, "Nice": 10},
        SITE: _agent(SITE) | {"ProgramArguments": [str(PROGRAM), *_web(lan)], "KeepAlive": True},
    }


def blocked_folder(root: Path = ROOT) -> str | None:
    return next((name for name in ("Documents", "Desktop", "Downloads") if root.is_relative_to(Path.home() / name)), None)


def _agent_dir() -> Path:
    return Path.home() / "Library/LaunchAgents"


def _check_folder() -> None:
    if name := blocked_folder():
        raise SystemExit(f"macOS does not let background jobs read your {name} folder. Move this project to "
                         f"{Path.home() / ROOT.name}, then run ./install.sh and this command again from there.")


def _start_mac(time: str, lan: bool, daily: bool) -> None:
    _check_folder()
    (DATA / "logs").mkdir(parents=True, exist_ok=True)
    _agent_dir().mkdir(parents=True, exist_ok=True)
    domain = f"gui/{os.getuid()}"
    for name, job in agents(time, lan).items():
        path = _agent_dir() / f"{name}.plist"
        system.call("launchctl", "bootout", f"{domain}/{name}")
        if name == JOB and not daily:
            path.unlink(missing_ok=True)
            continue
        path.write_bytes(plistlib.dumps(job))
        _must("launchctl", "bootstrap", domain, str(path), tries=15)


def _stop_mac() -> None:
    for name in (JOB, SITE):
        system.call("launchctl", "bootout", f"gui/{os.getuid()}/{name}")
        (_agent_dir() / f"{name}.plist").unlink(missing_ok=True)


def _task(name: str, trigger: str, args: list[str], wake: bool = False) -> str:
    python = Path(sys.executable).with_name("pythonw.exe")
    user = "\\".join(filter(None, (os.environ.get("USERDOMAIN"), os.environ.get("USERNAME"))))
    line = f'-m reellib.cli --home "{ROOT}" {" ".join(args)}'
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>{escape(ABOUT[name])}</Description></RegistrationInfo>
  <Triggers>
    {trigger}
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>{escape(user)}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <WakeToRun>{str(wake).lower()}</WakeToRun>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{escape(str(python))}</Command>
      <Arguments>{escape(line)}</Arguments>
      <WorkingDirectory>{escape(str(ROOT))}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


EVERY_MINUTE = """<TimeTrigger>
      <Repetition><Interval>PT1M</Interval><StopAtDurationEnd>false</StopAtDurationEnd></Repetition>
      <StartBoundary>2026-01-01T00:00:00</StartBoundary>
      <Enabled>true</Enabled>
    </TimeTrigger>"""


def import_task() -> str:
    return _task(IMPORT, EVERY_MINUTE, ["run", "--job"])


def tasks(time: str, lan: bool) -> dict[str, str]:
    every_day = f"""<CalendarTrigger>
      <StartBoundary>2026-01-01T{time.zfill(5)}:00</StartBoundary>
      <Enabled>true</Enabled>
      <ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>
    </CalendarTrigger>"""
    return {JOB: _task(JOB, every_day, ["daily"], WAKE.exists()), SITE: _task(SITE, EVERY_MINUTE, _web(lan))}


def _create_task(name: str, text: str) -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "task.xml"
        path.write_text(text, encoding="utf-16")
        _must("schtasks", "/Create", "/TN", name, "/XML", str(path), "/F")


def _start_windows(time: str, lan: bool, daily: bool) -> None:
    for name, text in tasks(time, lan).items():
        system.call("schtasks", "/End", "/TN", name)
        if name == JOB and not daily:
            system.call("schtasks", "/Delete", "/TN", name, "/F")
            continue
        _create_task(name, text)
    _website(False, 20)
    _must("schtasks", "/Run", "/TN", SITE)
    if lan:
        print("If Windows asks, allow Python on private networks.")


def _stop_windows() -> None:
    for name in (JOB, SITE):
        system.call("schtasks", "/End", "/TN", name)
        system.call("schtasks", "/Delete", "/TN", name, "/F")


def start(time: str, lan: bool, daily: bool = True) -> None:
    (_start_mac if system.MAC else _start_windows if system.WINDOWS else _start_linux)(time, lan, daily)
    if not _website(True, 90):
        print(f"The website has not started yet. If it stays that way, check that nothing else uses port {PORT}.")


def set_time(time: str, lan: bool) -> None:
    if system.MAC:
        domain, path = f"gui/{os.getuid()}", _agent_dir() / f"{JOB}.plist"
        system.call("launchctl", "bootout", f"{domain}/{JOB}")
        path.write_bytes(plistlib.dumps(agents(time, lan)[JOB]))
        _must("launchctl", "bootstrap", domain, str(path), tries=15)
    elif system.WINDOWS:
        _create_task(JOB, tasks(time, lan)[JOB])
    else:
        (_unit_dir() / f"{JOB}.timer").write_text(units(time, lan)[f"{JOB}.timer"], encoding="utf-8")
        _must("systemctl", "--user", "daemon-reload")
        _must("systemctl", "--user", "restart", f"{JOB}.timer")


def stop() -> None:
    (_stop_mac if system.MAC else _stop_windows if system.WINDOWS else _stop_linux)()


def daily_is_on() -> bool:
    if system.MAC:
        done = system.call("launchctl", "print", f"gui/{os.getuid()}/{JOB}")
    elif system.WINDOWS:
        done = system.call("schtasks", "/Query", "/TN", JOB)
    else:
        done = system.call("systemctl", "--user", "is-enabled", f"{JOB}.timer")
    return done.returncode == 0


def start_import() -> None:
    if system.WINDOWS:
        _create_task(IMPORT, import_task())
        _must("schtasks", "/Run", "/TN", IMPORT)
    elif system.MAC:
        _check_folder()
        (DATA / "logs").mkdir(parents=True, exist_ok=True)
        _agent_dir().mkdir(parents=True, exist_ok=True)
        domain, path = f"gui/{os.getuid()}", _agent_dir() / f"{IMPORT}.plist"
        system.call("launchctl", "bootout", f"{domain}/{IMPORT}")
        path.write_bytes(plistlib.dumps(import_agent()))
        _must("launchctl", "bootstrap", domain, str(path), tries=15)
    else:
        _unit_dir().mkdir(parents=True, exist_ok=True)
        (_unit_dir() / f"{IMPORT}.service").write_text(import_unit(), encoding="utf-8")
        _must("systemctl", "--user", "daemon-reload")
        _must("systemctl", "--user", "enable", f"{IMPORT}.service")
        _must("systemctl", "--user", "restart", f"{IMPORT}.service")
        system.call("loginctl", "enable-linger")


def finish_import() -> None:
    if system.WINDOWS:
        system.call("schtasks", "/Delete", "/TN", IMPORT, "/F")
    elif system.MAC:
        (_agent_dir() / f"{IMPORT}.plist").unlink(missing_ok=True)
    else:
        system.call("systemctl", "--user", "disable", f"{IMPORT}.service")
        (_unit_dir() / f"{IMPORT}.service").unlink(missing_ok=True)
        system.call("systemctl", "--user", "daemon-reload")


def stop_import() -> None:
    if system.WINDOWS:
        system.call("schtasks", "/End", "/TN", IMPORT)
    elif system.MAC:
        system.call("launchctl", "bootout", f"gui/{os.getuid()}/{IMPORT}")
    else:
        system.call("systemctl", "--user", "stop", f"{IMPORT}.service")
    finish_import()


UNITS = Path("/etc/systemd/system")
EARLY = 1


def _before(time: str) -> str:
    hour, minute = map(int, time.split(":"))
    early = (hour * 60 + minute - EARLY) % (24 * 60)
    return f"{early // 60:02}:{early % 60:02}"


def alarm(time: str) -> dict[str, str]:
    return {
        f"{ALARM}.service": f"""[Unit]
Description=savedddd: wake for the daily update

[Service]
Type=oneshot
ExecStart=systemd-inhibit --what=sleep:idle --who=savedddd --why="The daily update is about to start" --mode=block sleep {(EARLY + 2) * 60}
""",
        f"{ALARM}.timer": f"""[Unit]
Description=savedddd: wake for the daily update

[Timer]
OnCalendar=*-*-* {_before(time)}
AccuracySec=1s
WakeSystem=true

[Install]
WantedBy=timers.target
""",
    }


def _as_admin(commands: list[list[str]], otherwise: str) -> None:
    sudo = [] if os.getuid() == 0 else ["sudo"]
    if sudo and not sys.stdin.isatty() and system.call("sudo", "-n", "true").returncode:
        raise SystemExit(f"This needs your password. In your own terminal, run: {otherwise}")
    for command in commands:
        try:
            failed = subprocess.run([*sudo, *command]).returncode
        except OSError:
            failed = True
        if failed:
            raise SystemExit(f"This did not work: {' '.join([*sudo, *command])}")


def wake_timers() -> str | None:
    values = re.findall(r"0x([0-9a-f]{8})", system.call("powercfg", "/q", "SCHEME_CURRENT", "SUB_SLEEP", "RTCWAKE").stdout)
    return str(int(values[-2], 16)) if len(values) > 1 else None


def _set_wake_timers(value: str) -> None:
    for args in (("/setacvalueindex", "SCHEME_CURRENT", "SUB_SLEEP", "RTCWAKE", value), ("/setactive", "SCHEME_CURRENT")):
        if system.call("powercfg", *args).returncode:
            print("Windows did not let this change the power plan. Turn on Allow wake timers in the advanced power settings yourself.")
            return


def wake(time: str, lan: bool) -> None:
    if system.WINDOWS:
        _create_task(JOB, tasks(time, lan)[JOB])
        _set_wake_timers("1")
    elif system.MAC:
        _as_admin([["pmset", "repeat", "wake", "MTWRFSU", f"{_before(time)}:00"]],
                  f"sudo pmset repeat wake MTWRFSU {_before(time)}:00")
    else:
        if not shutil.which("systemd-inhibit"):
            raise SystemExit("This needs systemd.")
        with tempfile.TemporaryDirectory() as folder:
            files = [Path(folder) / name for name in alarm(time)]
            for path, text in zip(files, alarm(time).values(), strict=True):
                path.write_text(text, encoding="utf-8")
            _as_admin([["install", "-m", "644", *map(str, files), str(UNITS)], ["systemctl", "daemon-reload"],
                       ["systemctl", "enable", f"{ALARM}.timer"], ["systemctl", "restart", f"{ALARM}.timer"]], "uv run savedddd wake")


def unwake(time: str | None, timers: str | None) -> None:
    if system.WINDOWS:
        if time and daily_is_on():
            _create_task(JOB, tasks(time, False)[JOB])
        if timers and timers != "1":
            _set_wake_timers(timers)
    elif system.MAC:
        _as_admin([["pmset", "repeat", "cancel"]], "sudo pmset repeat cancel")
    else:
        names = [f"{UNITS}/{name}" for name in alarm("12:00")]
        _as_admin([["systemctl", "disable", "--now", f"{ALARM}.timer"], ["rm", "-f", *names], ["systemctl", "daemon-reload"]],
                  f"sudo systemctl disable --now {ALARM}.timer; sudo rm -f {' '.join(names)}")
