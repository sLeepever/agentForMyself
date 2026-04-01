"""
记忆系统工具插件。
支持：保存记忆、查询记忆、删除记忆、列出所有记忆
持久化：使用本地 JSON 文件存储
"""
import os
import json
import time


# 记忆存储文件路径
_MEMORY_DIR = os.getenv("MEMORY_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data"))
_MEMORY_FILE = os.path.join(_MEMORY_DIR, "memories.json")


def _ensure_dir():
    """确保数据目录存在"""
    os.makedirs(_MEMORY_DIR, exist_ok=True)


def _load_memories() -> list:
    """从文件加载所有记忆"""
    _ensure_dir()
    if not os.path.exists(_MEMORY_FILE):
        return []
    try:
        with open(_MEMORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return []


def _save_memories(memories: list) -> None:
    """保存所有记忆到文件"""
    _ensure_dir()
    with open(_MEMORY_FILE, "w", encoding="utf-8") as f:
        json.dump(memories, f, ensure_ascii=False, indent=2)


def save_memory(content: str, tag: str = "") -> dict:
    """保存一条记忆"""
    memories = _load_memories()
    # 用已有最大 ID + 1，避免删除后 ID 重复
    max_id = max((m["id"] for m in memories), default=0)
    memory = {
        "id": max_id + 1,
        "content": content,
        "tag": tag,
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    memories.append(memory)
    _save_memories(memories)
    return {"success": True, "memory": memory}


def search_memories(keyword: str) -> dict:
    """按关键词搜索记忆"""
    memories = _load_memories()
    results = [
        m for m in memories
        if keyword.lower() in m["content"].lower() or keyword.lower() in m.get("tag", "").lower()
    ]
    return {"keyword": keyword, "count": len(results), "results": results}


def list_all_memories() -> dict:
    """列出所有记忆"""
    memories = _load_memories()
    return {"count": len(memories), "memories": memories}


def delete_memory(memory_id: int) -> dict:
    """按 ID 删除一条记忆"""
    memories = _load_memories()
    before = len(memories)
    memories = [m for m in memories if m["id"] != memory_id]
    if len(memories) == before:
        return {"success": False, "error": f"未找到 ID 为 {memory_id} 的记忆"}
    _save_memories(memories)
    return {"success": True, "deleted_id": memory_id}


def register(mcp) -> None:
    """注册记忆工具"""

    @mcp.tool()
    async def memory_save(content: str, tag: str = "") -> str:
        """保存一条记忆，用于记住用户的偏好、习惯或重要信息。

        Args:
            content: 要记住的内容，如"用户常查广州天气"、"用户喜欢简洁回答"
            tag: 可选标签，方便分类，如"偏好"、"城市"、"习惯"
        """
        result = save_memory(content, tag)
        return json.dumps(result, ensure_ascii=False)

    @mcp.tool()
    async def memory_search(keyword: str) -> str:
        """按关键词搜索记忆。

        Args:
            keyword: 搜索关键词
        """
        result = search_memories(keyword)
        return json.dumps(result, ensure_ascii=False)

    @mcp.tool()
    async def memory_list() -> str:
        """列出所有已保存的记忆。"""
        result = list_all_memories()
        return json.dumps(result, ensure_ascii=False)

    @mcp.tool()
    async def memory_delete(memory_id: int) -> str:
        """按 ID 删除一条记忆。

        Args:
            memory_id: 要删除的记忆 ID
        """
        result = delete_memory(memory_id)
        return json.dumps(result, ensure_ascii=False)
