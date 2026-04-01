import asyncio
import json
import os
import sys
from openai import OpenAI
from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

load_dotenv()

MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
SYSTEM_PROMPT = """你是一个智能助手，可以查询全国任意城市的天气、搜索网络信息、进行数学计算、读写文件、管理记忆。

规则：
- 始终使用中文回答
- 调用工具后，根据返回结果给出自然、友好的回答，可以适当补充相关背景知识或建议
- 回答要有温度，不要像机器人一样干巴巴地输出数据
- 不要说"我明白了"、"好的"之类的废话，直接进入正题
- 重要：涉及文件操作时，必须把工具返回的 absolute_path 原样告诉用户，绝对不要自己编造路径
- 重要：所有数据必须来自工具返回值，绝对不要猜测或编造任何信息
"""
MAX_MESSAGES = 20


def mcp_tool_to_openai(tool) -> dict:
    """将 MCP Tool 转换为 OpenAI function calling 格式"""
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.inputSchema,
        }
    }


def _is_tool_call_message(message: dict) -> bool:
    """判断一条 assistant 消息是否包含 tool_calls"""
    return bool(message.get("tool_calls"))


def _is_tool_result_message(message: dict) -> bool:
    """判断一条消息是否是工具结果消息"""
    return message.get("role") == "tool"


def trim_messages(messages: list, max_messages: int = MAX_MESSAGES) -> list:
    """裁剪对话历史，保留最近 max_messages 条，不切断 tool_call/tool_result 对"""
    if len(messages) <= max_messages:
        return messages

    trimmed = messages[-max_messages:]

    # 去掉开头孤立的 tool result（对应的 tool_calls 已被裁掉）
    while trimmed and _is_tool_result_message(trimmed[0]):
        trimmed = trimmed[1:]

    # 如果开头是 assistant 且有 tool_calls，但后续 tool result 不全，也去掉
    if trimmed and trimmed[0].get("role") == "assistant" and _is_tool_call_message(trimmed[0]):
        trimmed = trimmed[1:]
        while trimmed and _is_tool_result_message(trimmed[0]):
            trimmed = trimmed[1:]

    return trimmed if trimmed else messages[-2:]


async def run_agent():
    server_params = StdioServerParameters(
        command=sys.executable,
        args=["mcp_server.py"],
        cwd=os.path.dirname(os.path.abspath(__file__)),
        env={**os.environ, "MCP_LOG_LEVEL": "WARNING"},
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools_result = await session.list_tools()
            openai_tools = [mcp_tool_to_openai(t) for t in tools_result.tools]

            client = OpenAI(
                base_url=os.getenv("OPENAI_BASE_URL"),
                api_key=os.getenv("OPENAI_API_KEY"),
            )

            messages = []

            # 多轮对话循环
            while True:
                user_query = input("\n你：").strip()
                if not user_query or user_query.lower() in ["exit", "quit", "退出"]:
                    print("再见！")
                    break

                messages.append({"role": "user", "content": user_query})
                messages = trim_messages(messages)

                # Agent Loop
                while True:
                    stream = client.chat.completions.create(
                        model=MODEL,
                        messages=[{"role": "system", "content": SYSTEM_PROMPT}] + messages,
                        tools=openai_tools,
                        stream=True,
                    )

                    # 流式收集响应
                    collected_content = ""
                    collected_tool_calls = {}  # index -> {id, name, arguments_parts}
                    text_started = False

                    for chunk in stream:
                        delta = chunk.choices[0].delta if chunk.choices else None
                        if not delta:
                            continue

                        # 流式打印文本
                        if delta.content:
                            if not text_started:
                                print("\n助手：", end="", flush=True)
                                text_started = True
                            print(delta.content, end="", flush=True)
                            collected_content += delta.content

                        # 收集工具调用（参数是分片传来的）
                        if delta.tool_calls:
                            for tc in delta.tool_calls:
                                idx = tc.index
                                if idx not in collected_tool_calls:
                                    collected_tool_calls[idx] = {
                                        "id": tc.id or "",
                                        "name": tc.function.name or "",
                                        "arguments_parts": []
                                    }
                                if tc.id:
                                    collected_tool_calls[idx]["id"] = tc.id
                                if tc.function and tc.function.name:
                                    collected_tool_calls[idx]["name"] = tc.function.name
                                if tc.function and tc.function.arguments:
                                    collected_tool_calls[idx]["arguments_parts"].append(tc.function.arguments)

                    if text_started:
                        print()

                    # 组装 assistant 消息
                    assistant_message = {"role": "assistant", "content": collected_content or None}

                    if collected_tool_calls:
                        tool_calls_list = []
                        for idx in sorted(collected_tool_calls.keys()):
                            tc = collected_tool_calls[idx]
                            tool_calls_list.append({
                                "id": tc["id"],
                                "type": "function",
                                "function": {
                                    "name": tc["name"],
                                    "arguments": "".join(tc["arguments_parts"]),
                                }
                            })
                        assistant_message["tool_calls"] = tool_calls_list

                    messages.append(assistant_message)

                    # 没有工具调用，本轮结束
                    if not collected_tool_calls:
                        break

                    # 执行工具调用
                    for idx in sorted(collected_tool_calls.keys()):
                        tc = collected_tool_calls[idx]
                        tool_name = tc["name"]
                        arguments_str = "".join(tc["arguments_parts"])
                        try:
                            arguments = json.loads(arguments_str)
                        except json.JSONDecodeError:
                            arguments = {}

                        try:
                            call_result = await session.call_tool(tool_name, arguments)
                            content_text = call_result.content[0].text if call_result.content else ""
                        except Exception as e:
                            content_text = f"工具调用失败：{str(e)}"

                        messages.append({
                            "role": "tool",
                            "tool_call_id": tc["id"],
                            "content": content_text,
                        })


if __name__ == "__main__":
    print("智能助手（OpenAI）已启动！输入 'exit' 或 'quit' 退出。")
    asyncio.run(run_agent())
