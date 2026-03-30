"""
计算器工具插件。
支持：加减乘除、幂运算（**）、平方根 sqrt()、百分比（x%）
安全：使用 ast 模块解析，不调用 eval()
"""
import ast
import math
import json
import operator
import re


# 允许的二元运算符
_BINOP_MAP = {
    ast.Add:      operator.add,
    ast.Sub:      operator.sub,
    ast.Mult:     operator.mul,
    ast.Div:      operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod:      operator.mod,
    ast.Pow:      operator.pow,
}

# 允许的一元运算符
_UNARYOP_MAP = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

# 允许调用的函数白名单
_SAFE_FUNCTIONS = {
    "sqrt":  math.sqrt,
    "abs":   abs,
    "round": round,
    "floor": math.floor,
    "ceil":  math.ceil,
}


def _safe_eval(node):
    """递归求值 AST 节点，只处理白名单内的节点类型"""
    if isinstance(node, ast.Expression):
        return _safe_eval(node.body)

    elif isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)):
            return node.value
        raise ValueError(f"不支持的常量类型：{type(node.value)}")

    elif isinstance(node, ast.BinOp):
        op_type = type(node.op)
        if op_type not in _BINOP_MAP:
            raise ValueError(f"不支持的运算符：{op_type.__name__}")
        left = _safe_eval(node.left)
        right = _safe_eval(node.right)
        return _BINOP_MAP[op_type](left, right)

    elif isinstance(node, ast.UnaryOp):
        op_type = type(node.op)
        if op_type not in _UNARYOP_MAP:
            raise ValueError(f"不支持的一元运算符：{op_type.__name__}")
        return _UNARYOP_MAP[op_type](_safe_eval(node.operand))

    elif isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name):
            raise ValueError("不支持复杂函数调用")
        func_name = node.func.id
        if func_name not in _SAFE_FUNCTIONS:
            raise ValueError(f"不允许调用函数：{func_name}，仅支持：{list(_SAFE_FUNCTIONS)}")
        args = [_safe_eval(arg) for arg in node.args]
        return _SAFE_FUNCTIONS[func_name](*args)

    else:
        raise ValueError(f"不支持的表达式类型：{type(node).__name__}")


def calculate(expression: str) -> dict:
    """对数学表达式安全求值"""
    # 预处理百分比：把 数字% 替换为 (数字/100)
    processed = re.sub(r'(\d+(?:\.\d+)?)\s*%', r'(\1/100)', expression.strip())

    try:
        tree = ast.parse(processed, mode='eval')
        result = _safe_eval(tree)

        # 整数结果转为 int
        if isinstance(result, float) and result.is_integer():
            result = int(result)

        return {"expression": expression, "result": result, "error": None}
    except ZeroDivisionError:
        return {"expression": expression, "result": None, "error": "除数不能为零"}
    except ValueError as e:
        return {"expression": expression, "result": None, "error": str(e)}
    except SyntaxError:
        return {"expression": expression, "result": None, "error": f"表达式语法错误：{processed}"}


def register(mcp) -> None:
    """注册计算器工具"""

    @mcp.tool()
    async def calculator(expression: str) -> str:
        """对数学表达式进行安全计算。

        支持：加法(+)、减法(-)、乘法(*)、除法(/)、整除(//)、
              取模(%)、幂运算(**)、sqrt()、abs()、round()、floor()、ceil()。
        百分比：50% 会被处理为 0.5。

        示例：
            "2 + 3 * 4"   -> 14
            "sqrt(16)"    -> 4
            "2 ** 10"     -> 1024
            "100 * 15%"   -> 15

        Args:
            expression: 数学表达式字符串
        """
        result = calculate(expression)
        return json.dumps(result, ensure_ascii=False)
