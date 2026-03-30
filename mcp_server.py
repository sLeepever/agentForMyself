import importlib
import pkgutil
import sys
from mcp.server.fastmcp import FastMCP
from dotenv import load_dotenv

load_dotenv()

mcp = FastMCP("agentformyself")


def load_plugins(mcp: FastMCP) -> None:
    """扫描 tools/ 目录，自动加载所有包含 register(mcp) 函数的插件"""
    import tools
    for finder, module_name, is_pkg in pkgutil.iter_modules(tools.__path__):
        full_module_name = f"tools.{module_name}"
        try:
            module = importlib.import_module(full_module_name)
            if hasattr(module, "register") and callable(module.register):
                module.register(mcp)
        except Exception as e:
            print(f"[插件错误] {full_module_name}: {e}", file=sys.stderr)


load_plugins(mcp)


if __name__ == "__main__":
    mcp.run()
