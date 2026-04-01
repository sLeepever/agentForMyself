"""
文件操作工具插件。
支持：读取文件、写入文件、列出目录
支持绝对路径和相对路径（相对路径基于工作目录）
"""
import os
import json


# 相对路径时的默认工作目录（默认为启动 agent 时的当前目录）
_WORKSPACE = os.getenv("FILE_WORKSPACE", os.getcwd())


def _ensure_workspace():
    """确保工作目录存在"""
    os.makedirs(_WORKSPACE, exist_ok=True)


def _resolve_path(file_path: str) -> str:
    """解析路径：绝对路径直接用，相对路径拼接当前工作目录"""
    if os.path.isabs(file_path):
        return os.path.normpath(file_path)
    return os.path.normpath(os.path.join(_WORKSPACE, file_path))


def read_file(file_path: str) -> dict:
    """读取文件内容"""
    resolved = _resolve_path(file_path)
    if not os.path.exists(resolved):
        return {"absolute_path": resolved, "content": None, "error": f"文件不存在：{resolved}"}
    if not os.path.isfile(resolved):
        return {"absolute_path": resolved, "content": None, "error": f"不是文件：{resolved}"}
    try:
        with open(resolved, "r", encoding="utf-8") as f:
            content = f.read()
        return {"absolute_path": resolved, "content": content, "error": None}
    except Exception as e:
        return {"absolute_path": resolved, "content": None, "error": str(e)}


def write_file(file_path: str, content: str) -> dict:
    """写入文件内容（自动创建父目录）"""
    resolved = _resolve_path(file_path)
    try:
        parent = os.path.dirname(resolved)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(resolved, "w", encoding="utf-8") as f:
            f.write(content)
        # 验证文件确实写入成功
        if os.path.exists(resolved):
            return {"absolute_path": resolved, "size": os.path.getsize(resolved), "success": True, "error": None}
        return {"absolute_path": resolved, "success": False, "error": "文件写入后未找到"}
    except Exception as e:
        return {"absolute_path": resolved, "success": False, "error": str(e)}


def list_directory(dir_path: str = ".") -> dict:
    """列出目录内容"""
    resolved = _resolve_path(dir_path)
    if not os.path.exists(resolved):
        return {"absolute_path": resolved, "entries": None, "error": f"目录不存在：{resolved}"}
    if not os.path.isdir(resolved):
        return {"absolute_path": resolved, "entries": None, "error": f"不是目录：{resolved}"}
    try:
        entries = []
        for name in sorted(os.listdir(resolved)):
            full = os.path.join(resolved, name)
            entries.append({
                "name": name,
                "type": "dir" if os.path.isdir(full) else "file",
                "size": os.path.getsize(full) if os.path.isfile(full) else None,
            })
        return {"absolute_path": resolved, "entries": entries, "error": None}
    except Exception as e:
        return {"absolute_path": resolved, "entries": None, "error": str(e)}


def register(mcp) -> None:
    """注册文件操作工具"""

    @mcp.tool()
    async def file_read(file_path: str) -> str:
        """读取指定路径的文件内容。支持绝对路径和相对路径。

        Args:
            file_path: 文件路径，如 "notes.txt"、"C:/Users/pc/Desktop/test.txt"
        """
        result = read_file(file_path)
        return json.dumps(result, ensure_ascii=False)

    @mcp.tool()
    async def file_write(file_path: str, content: str) -> str:
        """将内容写入指定路径的文件。会自动创建父目录。支持绝对路径和相对路径。

        Args:
            file_path: 文件路径，如 "notes.txt"、"C:/Users/pc/Desktop/test.txt"
            content: 要写入的文本内容
        """
        result = write_file(file_path, content)
        return json.dumps(result, ensure_ascii=False)

    @mcp.tool()
    async def file_list(dir_path: str = ".") -> str:
        """列出指定目录下的所有文件和子目录。支持绝对路径和相对路径。

        Args:
            dir_path: 目录路径，如 "."、"C:/Users/pc/Desktop"
        """
        result = list_directory(dir_path)
        return json.dumps(result, ensure_ascii=False)
