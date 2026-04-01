import asyncio
import os
import sys
import anthropic
from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

load_dotenv()

MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6")
SYSTEM_PROMPT = """你是一个智能助手，可以查询全国任意城市的天气、搜索网络信息、进行数学计算、读写文件、管理记忆。

规则：
- 始终使用中文回答
- 调用工具后，根据返回结果给出自然、友好的回答，可以适当补充相关背景知识或建议
- 回答要有温度，不要像机器人一样干巴巴地输出数据
- 不要说"我明白了"、"好的"之类的废话，直接进入正题
- 当用户提到偏好或习惯时，主动使用记忆工具保存
- 重要：涉及文件操作时，必须把工具返回的 absolute_path 原样告诉用户，绝对不要自己编造路径
- 重要：所有数据必须来自工具返回值，绝对不要猜测或编造任何信息
"""
MAX_MESSAGES = 20


def mcp_tool_to_anthropic(tool) -> dict:
    """将 MCP Tool 转换为 Anthropic tools 格式"""
    return {
        "name": tool.name,
        "description": tool.description,
        "input_schema": tool.inputSchema
    }


def _is_tool_result_message(message: dict) -> bool:
    """判断一条 user 消息是否是工具结果消息"""
    content = message.get("content", [])
    if isinstance(content, list) and content:
        first = content[0]
        if isinstance(first, dict):
            return first.get("type") == "tool_result"
    return False


def trim_messages(messages: list, max_messages: int = MAX_MESSAGES) -> list:
    """裁剪对话历史，保留最近 max_messages 条，不切断 tool_use/tool_result 对"""
    if len(messages) <= max_messages:
        return messages

    trimmed = messages[-max_messages:]

    # 去掉开头孤立的 tool_result（对应的 tool_use 已被裁掉）
    while trimmed and trimmed[0]["role"] == "user" and _is_tool_result_message(trimmed[0]):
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
            anthropic_tools = [mcp_tool_to_anthropic(t) for t in tools_result.tools]

            client = anthropic.Anthropic(
                base_url=os.getenv("ANTHROPIC_BASE_URL"),
                api_key=os.getenv("ANTHROPIC_API_KEY")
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
                    text_started = False

                    with client.messages.stream(
                        model=MODEL,
                        max_tokens=1024,
                        system=SYSTEM_PROMPT,
                        tools=anthropic_tools,
                        messages=messages,
                    ) as stream:
                        for event in stream:
                            if event.type == "content_block_start":
                                if event.content_block.type == "text":
                                    print("\n助手：", end="", flush=True)
                                    text_started = True
                            elif event.type == "content_block_delta":
                                if event.delta.type == "text_delta":
                                    print(event.delta.text, end="", flush=True)

                        final_message = stream.get_final_message()

                    if text_started:
                        print()

                    assistant_content = []
                    tool_uses = []
                    for block in final_message.content:
                        assistant_content.append(block)
                        if block.type == "tool_use":
                            tool_uses.append(block)

                    messages.append({"role": "assistant", "content": assistant_content})

                    if not tool_uses:
                        break

                    tool_results = []
                    for tool_use in tool_uses:
                        try:
                            call_result = await session.call_tool(tool_use.name, tool_use.input)
                            content_text = call_result.content[0].text if call_result.content else ""
                            tool_results.append({
                                "type": "tool_result",
                                "tool_use_id": tool_use.id,
                                "content": content_text,
                            })
                        except Exception as e:
                            tool_results.append({
                                "type": "tool_result",
                                "tool_use_id": tool_use.id,
                                "is_error": True,
                                "content": str(e),
                            })

                    messages.append({"role": "user", "content": tool_results})


if __name__ == "__main__":
    print("智能助手已启动！输入 'exit' 或 'quit' 退出。")
    asyncio.run(run_agent())
