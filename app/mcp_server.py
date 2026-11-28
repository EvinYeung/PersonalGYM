from mcp.server.mcpserver import MCPServer
from app.tools import search_exercises, get_exercise_by_name, find_alternative_exercises

#创建MCP实例
mcp = MCPServer("PersonalGYM-Tools")

@mcp.tool()
def tool_search_exercises(available_equipment: list[str], target_muscles: list[str]) -> list[dict]:
    """根据用户可用器械和目标肌群，筛选出合适的力量训练动作列表。"""
    return search_exercises(available_equipment, target_muscles)

@mcp.tool()
def tool_get_exercise_detail(exercise_name: str) -> dict:
    """根据动作英文名称，查询该动作的详细分步指导说明和示范图片路径。"""
    detail = get_exercise_by_name(exercise_name)

    if detail is None:
        return {"error": f"未找到动作: {exercise_name}"}
    return detail

@mcp.tool()
def tool_find_alternatives(
    exercise_name: str,
    available_equipment: list[str] | None = None,
    limit: int = 5,
) -> list[dict]:
    """当用户不想做或无法完成某个动作时，按相同主练肌群查找可替代的平替动作。"""
    return find_alternative_exercises(
        exercise_name, 
        available_equipment,
        limit
    )
if __name__ == "__main__":
    mcp.run()