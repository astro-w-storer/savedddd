"""Run the daily update and the website in the background.

Linux uses systemd, macOS uses launchd and Windows uses Task Scheduler. None of them need an administrator.
"""
import os
import plistlib
import shutil
import socket
import sys
import tempfile
import time as clock
from pathlib import Path
from xml.sax.saxutils import escape

from . import system
from .db import DATA, ROOT

PORT = 8420
JOB, SITE = "savedddd-daily", "savedddd-website"
ABOUT = {JOB: "savedddd: daily update", SITE: "savedddd: website and MCP server"}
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
    """Wait for the website to answer, or to stop. False if it has not by then."""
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


# ---------- Linux ----------

def units(time: str, lan: bool) -> dict[str, str]:
    safe = lambda value: str(value).replace("%", "%%")
    service = f'WorkingDirectory={safe(ROOT)}\nEnvironment="PATH={safe(_path())}" "REELLIB_HOME={safe(ROOT)}"\n'
    keep_awake = ('systemd-inhibit --what=sleep:idle --who=savedddd --why="Downloading and tagging posts" --mode=block '
                  if shutil.which("systemd-inhibit") else "")
    return {
        f"{JOB}.service": f"""[Unit]
Description={ABOUT[JOB]}
StartLimitIntervalSec=1h
StartLimitBurst=4

[Service]
Type=oneshot
{service}ExecStart={keep_awake}"{safe(PROGRAM)}" daily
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
{service}ExecStart="{safe(PROGRAM)}" {" ".join(_web(lan))}
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
""",
    }


def _unit_dir() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd/user"


def _start_linux(time: str, lan: bool) -> None:
    folder = _unit_dir()
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in units(time, lan).items():
        (folder / name).unlink(missing_ok=True)  # it may be a link to an older copy
        (folder / name).write_text(text, encoding="utf-8")
    _must("systemctl", "--user", "daemon-reload")
    _must("systemctl", "--user", "enable", f"{JOB}.timer", f"{SITE}.service")
    _must("systemctl", "--user", "restart", f"{JOB}.timer", f"{SITE}.service")
    if system.call("loginctl", "enable-linger").returncode:
        print("To keep both running while you are logged out, run: sudo loginctl enable-linger $USER")


def _stop_linux() -> None:
    system.call("systemctl", "--user", "disable", "--now", f"{JOB}.timer", f"{SITE}.service")
    for name in units("12:00", False):
        (_unit_dir() / name).unlink(missing_ok=True)
    _must("systemctl", "--user", "daemon-reload")


# ---------- macOS ----------

def agents(time: str, lan: bool) -> dict[str, dict]:
    hour, minute = map(int, time.split(":"))
    logs = DATA / "logs"
    shared = lambda name: {
        "Label": name,
        "WorkingDirectory": str(ROOT),
        "EnvironmentVariables": {"PATH": _path() + ":/usr/sbin:/sbin", "REELLIB_HOME": str(ROOT)},
        "StandardOutPath": str(logs / f"{name}.log"),
        "StandardErrorPath": str(logs / f"{name}.log"),
        "RunAtLoad": True,
    }
    return {
        # launchd skips a time that passes while the Mac is off, so this also runs at login and checks if it is due.
        JOB: shared(JOB) | {"ProgramArguments": ["/usr/bin/caffeinate", "-i", str(PROGRAM), "daily", "--if-due", time],
                            "StartCalendarInterval": {"Hour": hour, "Minute": minute}, "Nice": 10},
        SITE: shared(SITE) | {"ProgramArguments": [str(PROGRAM), *_web(lan)], "KeepAlive": True},
    }


def blocked_folder(root: Path = ROOT) -> str | None:
    """macOS stops background jobs reading these folders."""
    return next((name for name in ("Documents", "Desktop", "Downloads") if root.is_relative_to(Path.home() / name)), None)


def _agent_dir() -> Path:
    return Path.home() / "Library/LaunchAgents"


def _start_mac(time: str, lan: bool) -> None:
    if name := blocked_folder():
        raise SystemExit(f"macOS does not let background jobs read your {name} folder. Move this project to "
                         f"{Path.home() / ROOT.name}, then run ./install.sh and this command again from there.")
    (DATA / "logs").mkdir(parents=True, exist_ok=True)
    _agent_dir().mkdir(parents=True, exist_ok=True)
    domain = f"gui/{os.getuid()}"
    for name, job in agents(time, lan).items():
        path = _agent_dir() / f"{name}.plist"
        system.call("launchctl", "bootout", f"{domain}/{name}")
        path.write_bytes(plistlib.dumps(job))
        _must("launchctl", "bootstrap", domain, str(path), tries=15)  # the old one can take a moment to stop


def _stop_mac() -> None:
    for name in (JOB, SITE):
        system.call("launchctl", "bootout", f"gui/{os.getuid()}/{name}")
        (_agent_dir() / f"{name}.plist").unlink(missing_ok=True)


# ---------- Windows ----------

def tasks(time: str, lan: bool) -> dict[str, str]:
    python = Path(sys.executable).with_name("pythonw.exe")  # runs without a window
    every_day = f"""<CalendarTrigger>
      <StartBoundary>2026-01-01T{time.zfill(5)}:00</StartBoundary>
      <Enabled>true</Enabled>
      <ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>
    </CalendarTrigger>"""
    # Starting at sign-in needs an administrator. Trying every minute does not, and it brings the website back if it stops.
    every_minute = """<TimeTrigger>
      <Repetition><Interval>PT1M</Interval><StopAtDurationEnd>false</StopAtDurationEnd></Repetition>
      <StartBoundary>2026-01-01T00:00:00</StartBoundary>
      <Enabled>true</Enabled>
    </TimeTrigger>"""
    user = "\\".join(filter(None, (os.environ.get("USERDOMAIN"), os.environ.get("USERNAME"))))

    def task(name: str, trigger: str, args: list[str]) -> str:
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
    return {JOB: task(JOB, every_day, ["daily"]), SITE: task(SITE, every_minute, _web(lan))}


def _create_task(name: str, text: str) -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "task.xml"
        path.write_text(text, encoding="utf-16")
        _must("schtasks", "/Create", "/TN", name, "/XML", str(path), "/F")


def _start_windows(time: str, lan: bool) -> None:
    for name, text in tasks(time, lan).items():
        system.call("schtasks", "/End", "/TN", name)
        _create_task(name, text)
    _website(False, 20)  # a new one cannot start while the old one still holds the port
    _must("schtasks", "/Run", "/TN", SITE)
    if lan:
        print("If Windows asks, allow Python on private networks.")


def _stop_windows() -> None:
    for name in (JOB, SITE):
        system.call("schtasks", "/End", "/TN", name)
        system.call("schtasks", "/Delete", "/TN", name, "/F")


# ---------- all ----------

def start(time: str, lan: bool) -> None:
    (_start_mac if system.MAC else _start_windows if system.WINDOWS else _start_linux)(time, lan)
    if not _website(True, 90):
        print(f"The website has not started yet. If it stays that way, check that nothing else uses port {PORT}.")


def set_time(time: str, lan: bool) -> None:
    """Move the daily update and leave the website running. The website itself calls this."""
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
