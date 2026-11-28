import asyncio
import sys
import json

from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from app.config import BASE_DIR

# 传入当前虚拟环境
server_params = StdioServerParameters(
    command=sys.executable,
    args=["-m", "app.mcp_server"],
    cwd=str(BASE_DIR)
)

async def call_mcp_tool(tool_name: str, arguments: dict) -> list[dict]:
    # 自动上下文管理，读写两个异步流
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            # 握手
            await session.initialize()
            
            call_result = await session.call_tool(tool_name, arguments)

            # MCP返回的json转为dict
            results = []
            for item in call_result.content:
                if not item.text.strip():
                    continue
                try:
                    data = json.loads(item.text)
                except json.JSONDecodeError:
                    raise RuntimeError(f"MCP 工具 {tool_name} 返回异常，原始内容: {item.text}")
                #拆分列表,若不是就整体添加
                if isinstance(data, list):
                    results.extend(data)
                else:
                    results.append(data)
            return results

# 将异步函数同步化
def call_mcp_tool_sync(tool_name: str, arguments: dict) -> dict:
    return asyncio.run(call_mcp_tool(tool_name, arguments))

if __name__ == "__main__":
    res = call_mcp_tool_sync(
        "tool_find_alternatives",
        {"exercise_name": "Barbell Full Squat", "available_equipment": ["machine"], "limit": 3},
    )
    print("平替数量:", len(res))
    print("第 1 个平替:", res[0]["name"], "| 器械:", res[0]["equipment"])