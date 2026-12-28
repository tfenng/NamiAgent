"""tools.py —— 第 2 课的注册表 + 第 3 课加固：文件工具只认工作区，shell 固定目录、限时、跑在沙箱里"""
import subprocess
import sys
import urllib.request

from permissions import (WORKSPACE, resolve_in_workspace, sandbox_argv,
                         sandbox_available, sandbox_enabled)

MAX_OUTPUT = 8000
TOOLS = {}


def tool(name, description, parameters):
    def decorator(func):
        TOOLS[name] = {
            "schema": {"type": "function", "function": {
                "name": name, "description": description, "parameters": parameters}},
            "func": func,
        }
        return func
    return decorator


def get_schemas():
    return [t["schema"] for t in TOOLS.values()]


def _params(**props):
    return {"type": "object",
            "properties": {k: {"type": "string", "description": v} for k, v in props.items()},
            "required": list(props)}


@tool("list_dir", "列出工作区内某个目录下的文件和子目录。", _params(path="目录路径，工作区根目录写 ."))
def list_dir(path="."):
    p = resolve_in_workspace(path)
    if p is None:                      # 双保险：即使绕过了权限检查，这里还会拦
        return "[错误] 路径在工作区之外"
    return "\n".join(sorted(x.name + ("/" if x.is_dir() else "") for x in p.iterdir())) or "(空目录)"


@tool("read_file", "读取一个文本文件的内容。", _params(path="文件路径"))
def read_file(path):
    p = resolve_in_workspace(path)
    if p is None:
        return "[错误] 路径在工作区之外"
    return p.read_text(encoding="utf-8")


@tool("write_file", "把内容写入文件，已存在则覆盖。", _params(path="文件路径", content="完整内容"))
def write_file(path, content):
    p = resolve_in_workspace(path)
    if p is None:
        return "[错误] 路径在工作区之外"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return f"已写入 {p.relative_to(WORKSPACE)}（{len(content)} 字符）"


_warned_no_sandbox = False


def _warn_no_sandbox():
    """没有沙箱时提醒一次：run_shell 就只剩"固定工作目录"这一层保护了。"""
    global _warned_no_sandbox
    if _warned_no_sandbox:
        return
    _warned_no_sandbox = True
    if not sandbox_enabled():
        why = "沙箱被 NAMI_SANDBOX=0 关掉了"
    else:
        why = "没有 bubblewrap（bwrap）"
    print(f"[提示] {why}，shell 命令不在沙箱里跑（只固定了工作目录）。"
          "想要真正的隔离：sudo apt install bubblewrap", file=sys.stderr)


@tool("run_shell",
      "在工作区执行一条 shell 命令。命令跑在沙箱里：看不到工作区以外的文件"
      "（比如 ~/.ssh），也连不上网络。找不到工作区外的文件时，请告诉用户它被限制了。",
      _params(command="要执行的命令"))
def run_shell(command, timeout=30):
    if not (sandbox_enabled() and sandbox_available()):
        _warn_no_sandbox()
    try:
        p = subprocess.run(sandbox_argv(command), cwd=WORKSPACE,
                           capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return f"[超时] 命令执行超过 {timeout} 秒，已终止。"
    return f"[exit {p.returncode}]\n{p.stdout}{p.stderr}"


@tool("fetch_url", "抓取网页文本，url 以 http/https 开头。", _params(url="完整的 URL"))
def fetch_url(url):
    req = urllib.request.Request(url, headers={"User-Agent": "nami-agent"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read().decode("utf-8", errors="replace")


def execute(name, args):
    """执行工具，永远返回字符串，永远不抛异常"""
    if name not in TOOLS:
        return f"Error: 不存在工具 '{name}'，可用工具：{', '.join(TOOLS)}"
    try:
        result = str(TOOLS[name]["func"](**args))
    except Exception as e:
        return f"Error: {type(e).__name__}: {e}"
    if len(result) > MAX_OUTPUT:
        result = result[:MAX_OUTPUT] + f"\n...（已截断，共 {len(result)} 字符）"
    return result
