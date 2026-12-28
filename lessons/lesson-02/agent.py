"""agent.py —— 第 2 课：主循环不再认识任何具体工具"""
import codecs
import json
import os
import sys

from dotenv import load_dotenv
from openai import OpenAI

from tools import get_schemas, execute

# Load settings from .env (existing environment variables take precedence).
load_dotenv()

# ---------- 终端编码兜底 ----------
# 终端送来的字节不一定是 UTF-8：有些中文终端发的是 GBK，有些 tty 会把多字节字符里的
# 0x9C 之类控制字符弄坏。UTF-8 解不开会直接抛异常打断程序，这里改成
# “UTF-8 解不开就用 GB18030 再试一次”，坏字节顶多变成乱码，不会让程序崩。
def _decode_fallback(exc):
    if isinstance(exc.object, bytes):
        try:
            return exc.object[exc.start:].decode("gb18030"), len(exc.object)
        except UnicodeDecodeError:
            pass
    return "�", exc.end


codecs.register_error("nami_gbk", _decode_fallback)
try:
    sys.stdin.reconfigure(errors="nami_gbk")   # 本进程里所有 input() 都受益
except Exception:
    pass

client = OpenAI(
    api_key=os.environ["API_KEY"],
    base_url=os.environ.get("BASE_URL", "https://api.deepseek.com"),
)
MODEL = os.environ.get("MODEL", "deepseek-flash")
MAX_STEPS = 20   # 防止模型陷入无限循环

SYSTEM = ("你是一个能使用工具的助手，在用户当前目录下完成任务。"
          "必要时调用工具，完成后用简洁的语言汇报结果。")


def run(user_input, messages):
    messages.append({"role": "user", "content": user_input})

    for _ in range(MAX_STEPS):
        resp = client.chat.completions.create(model=MODEL, messages=messages, tools=get_schemas())
        msg = resp.choices[0].message
        messages.append(msg.model_dump(exclude_none=True))

        # 没有工具调用，说明模型给出了最终回答
        if not msg.tool_calls:
            return msg.content or ""

        # 模型可能一轮里请求多个工具，每个都必须回应
        for call in msg.tool_calls:
            name = call.function.name
            try:
                args = json.loads(call.function.arguments or "{}")
            except json.JSONDecodeError:
                result = "Error: 参数不是合法的 JSON"
            else:
                print(f"🔧 {name}({call.function.arguments[:80]})")
                result = execute(name, args)
            messages.append({"role": "tool", "tool_call_id": call.id, "content": result})

    return "（达到最大步数，已停止）"


if __name__ == "__main__":
    messages = [{"role": "system", "content": SYSTEM}]
    while True:
        q = input("你> ").strip()
        if not q:                # 空输入直接跳过：模型接口不接受空消息（400）
            continue
        if q in ("exit", "quit"):
            break
        print("\n" + run(q, messages) + "\n")
