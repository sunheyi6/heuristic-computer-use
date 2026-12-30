"""Read only the visible counters in the current YouTube Studio Chrome profile."""

import json
import os
import re
import shutil
import subprocess
import uuid
from pathlib import Path
from time import sleep

from hcu import Unavailable

# Do not return comments, video titles, links, email, or page HTML to the learner.
READ_CARD = r"""(() => {
 const text = document.body.innerText;
 const start = text.search(/当前订阅人数|Current subscribers/i);
 const end = start < 0 ? -1 : text.slice(start).search(/前往频道数据分析|Go to channel analytics|热门内容|Top content/i);
 const title = document.querySelector('#entity-name')?.innerText?.trim();
 const section = start < 0 ? '' : text.slice(start, start+(end < 0 ? 180 : Math.min(260,end)));
 const rows = section.split('\n').map(x=>x.trim()).filter(x =>
    /^(当前订阅人数|Current subscribers|过去 28 天|Last 28 days|观看次数|Views|观看时长|Watch time|[+\d−–-])/i.test(x))
 if (location.origin !== 'https://studio.youtube.com' || !title || rows.length < 2) return {pending:true};
 return {path:location.pathname,title,section:rows.join('\n')};
})()"""


def _command():
    executable = shutil.which("opencli")
    if not executable:
        raise Unavailable("未找到 OpenCLI，请检查 Chrome 连接")
    if os.name != "nt":
        return [executable]
    # Avoid cmd.exe interpreting JavaScript operators in a .cmd shim.
    executable = Path(executable)
    node = shutil.which("node.exe")
    package = executable.parent / "node_modules" / "@jackwener" / "opencli"
    if node and (package / "package.json").exists():
        cli = json.loads((package / "package.json").read_text("utf-8"))["bin"]
        return [node, str(package / (cli if isinstance(cli, str) else cli["opencli"]))]
    raise Unavailable("需要 npm 安装的 OpenCLI 与 Node.js")


def studio(channel_id):
    if not re.fullmatch(r"UC[A-Za-z0-9_-]{22}", channel_id):
        raise Unavailable("请配置 YouTube Studio 频道 ID")
    session = "hcu-studio-" + uuid.uuid4().hex[:10]
    command = [*_command(), "browser", session]
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {
            "SYSTEMROOT",
            "WINDIR",
            "TMP",
            "TEMP",
            "HOME",
            "USERPROFILE",
            "LOCALAPPDATA",
            "APPDATA",
            "PATH",
            "PATHEXT",
            "OPENCLI_DAEMON_PORT",
            "OPENCLI_PROFILE",
            "NO_PROXY",
            "LANG",
            "COMSPEC",
        }
    }
    env.update(
        OPENCLI_WINDOW="background", OPENCLI_BROWSER_CONNECT_TIMEOUT="10", NODE_NO_WARNINGS="1", NO_COLOR="1"
    )

    def cli(*args):
        try:
            proc = subprocess.run(
                [*command, *args],
                capture_output=True,
                timeout=32,
                env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if not proc.returncode:
                return proc.stdout.decode("utf-8")
        except (OSError, UnicodeError, subprocess.TimeoutExpired):
            pass
        raise Unavailable("OpenCLI 无法连接，请打开已登录的 Chrome 并检查扩展")

    try:
        cli("open", "https://studio.youtube.com/")
        for _ in range(8):
            try:
                card = json.loads(cli("eval", READ_CARD))
            except ValueError:
                card = {}
            if card.get("section"):
                if card.get("path", "").rstrip("/") != "/channel/" + channel_id:
                    raise Unavailable("当前 Chrome 频道与绑定账号不符，已跳过")
                return {
                    "platform": "youtube",
                    "studio": {"id": channel_id, "title": card["title"], "section": card["section"]},
                }
            sleep(1)
        raise Unavailable("YouTube Studio 未显示订阅数据，请检查频道登录状态")
    finally:
        try:
            cli("close")
        except Unavailable:
            pass
