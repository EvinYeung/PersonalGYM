import json 
from typing import Annotated, TypedDict

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages

from app.config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL
from app.mcp_client import call_mcp_tool_sync

@tool
def find_alternatives(
    exercise_name: str,
    available_equipment: list[str] | None = None,
    limit: int=5
) -> str:
    """当用户觉得某个动作不合适、没器械或身体不适时，查找同肌群的平替动作。"""
    res = call_mcp_tool_sync(
        "tool_find_alternatives",
        {
            "exercise_name" : exercise_name,
            "available_equipment": available_equipment,
            "limit": limit
        }
    )
    return json.dumps(res, ensure_ascii=False)

@tool
def get_exercise_detail(exercise_name: str) -> str:
    """根据动作英文名称，查询详细动作步骤和示范图片路径。"""
    res = call_mcp_tool_sync(
        "tool_get_exercise_detail",
        {
            "exercise_name": exercise_name 
        }
    )
    return json.dumps(res, ensure_ascii=False)

TOOLS = [find_alternatives, get_exercise_detail]
TOOLS_BY_NAME = {t.name: t for t in TOOLS}

llm = ChatOpenAI(
    model= DEEPSEEK_MODEL,
    temperature=0.3,
    api_key=DEEPSEEK_API_KEY,
    base_url=DEEPSEEK_BASE_URL
)
#绑定工具
llm_with_tools = llm.bind_tools(TOOLS)

class ChatState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]

def agent_node(state: ChatState):
    response = llm_with_tools.invoke(state["messages"])
    return {"messages": [response]}

def tool_node(state:ChatState):
    # 取最后的信息
    last_msg = state["messages"][-1]
    tool_message = []
    for tc in last_msg.tool_calls:
        print(f"🛠️ Agent 决定调用工具: {tc['name']} | 参数: {tc['args']}")
        tool_fn = TOOLS_BY_NAME[tc["name"]]
        output = tool_fn.invoke(tc["args"])
        tool_message.append(
            ToolMessage(content=str(output), tool_call_id=tc["id"])
        )
    return {"messages": tool_message}

def should_continue(state: ChatState) -> str:
    last_msg = state["messages"][-1]
    if last_msg.tool_calls:
        return "tools"
    return "end"

workflow = StateGraph(ChatState)

workflow.add_node("agent", agent_node)
workflow.add_node("tools", tool_node)

workflow.set_entry_point("agent")
workflow.add_conditional_edges(
    "agent",
    should_continue,
    {
        "tools": "tools",
        "end": END
    }
)

workflow.add_edge("tools", "agent")

chat_agent = workflow.compile()

if __name__ == "__main__":
    system_prompt = """你是一名专业健身教练。用户当前的第 3 天腿部计划包含：
    - Barbell Full Squat [4x8]
    - Stiff-Legged Barbell Deadlift [4x8]
    - Leg Extensions [3x12]
    请根据用户需求，主动调用工具查找平替动作或动作详情，并用中文给出清晰建议。"""

    result = chat_agent.invoke({
        "messages": [
            SystemMessage(content=system_prompt),
            HumanMessage(content="我今天腰有点累，帮我把第 3 天的 Barbell Full Squat 换成一个腿部器械（machine）平替动作，并选一个最稳的告诉我具体怎么练。"),
        ]
    })

    print("\n=== 教练最终回复 ===")
    print(result["messages"][-1].content)