import json 
from typing import Annotated, TypedDict

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage, ToolMessage, AIMessage, RemoveMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages

from langgraph.checkpoint.memory import MemorySaver

from app.config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL
from app.mcp_client import call_mcp_tool_sync

from app.memory_store import init_db, add_memory, get_memories,invalidate_memory

from app.rag import hybrid_search

CURRENT_USER_ID = "user_001"
init_db()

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

@tool
def save_user_memory(memory_type: str, content: str) -> str:
    """当用户提到长期伤病、身体不适、讨厌或拉黑某个动作、器械偏好时，保存为长期记忆。
    memory_type 只能填以下三个之一：'injury'（伤病/不适）、'dislike'（拉黑动作）、'preference'（偏好）。
    """
    add_memory(CURRENT_USER_ID, memory_type, content)
    return f"已保存长期记忆：[{memory_type}] {content}"

@tool
def forget_user_memory(target_description: str) -> str:
    """当用户明确表示某个旧伤已康复、或以前的禁忌/偏好已经改变时，调用此工具把对应的旧记忆设为失效。
    参数 target_description 请填写需要取消的【旧记忆本身的内容或关键词】（例如“左膝旧伤，避开腿屈伸”），不要写“已康复”。"""
    result = invalidate_memory(CURRENT_USER_ID, target_description)
    return result

@tool
def search_exercises_by_meaning(
    query: str,
    available_equipment: list[str] | None = None,
    top_k: int = 5
)-> str:
    """当用户用自然语言描述模糊需求找动作时（例如“坐着练的护腰练腿动作”“适合新手的居家练背”），用语义混合检索查找最匹配的动作。"""
    res = hybrid_search(query, available_equipment, top_k)
    return json.dumps(res, ensure_ascii=False)

TOOLS = [find_alternatives, get_exercise_detail, save_user_memory, search_exercises_by_meaning,forget_user_memory]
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
    summary: str
    last_reply: str

def agent_node(state: ChatState):
    # 检查有无摘要
    summary = state.get("summary","")
    send_message = []

    for m in state["messages"]:
        if isinstance(m, SystemMessage) and summary:
            merged_text = m.content + "[之前对话摘要]: \n" + summary
            send_message.append(SystemMessage(content=merged_text))
        else:
            send_message.append(m)

    response = llm_with_tools.invoke(send_message)
    return {"messages": [response], "last_reply": response.content}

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
    #兜底调用 .get()函数有就取，没有也不报错
    for bad_tc in last_msg.invalid_tool_calls:
        print(f"工具格式有误，退回重写:{bad_tc.get('name')}")
        tool_message.append(
            ToolMessage(
                content=f"工具参数格式有误，请修正后重试：{bad_tc.get('error')}",
                tool_call_id=bad_tc["id"],
            )
        )
    return {"messages": tool_message}

def summarize_node(state: ChatState):
    old_summary = state.get("summary", "")
    history_text = ""
    delete_messages = []

    # 保留系统提示词
    for m in state["messages"]:
        if isinstance(m, SystemMessage):
            continue

        # 删除用户，大模型的对话，工具json
        # RemoveMessage(id=m.id)
        delete_messages.append(RemoveMessage(id=m.id))

        #摘要只写用户，大模型对话，不写工具的
        if isinstance(m, HumanMessage):
            history_text += f"用户: {m.content}\n"
        elif isinstance(m, AIMessage) and m.content:
            history_text += f"教练: {m.content}\n"

    prompt = f"""请把下面的健身教练对话浓缩成简短的中文摘要（150字以内），重点保留用户的身体状态、讨论过的动作和调整结论。
                已有摘要：{old_summary}
                新增对话：
                {history_text}"""

    #调用不带tool的llm压缩
    summary_response = llm.invoke(prompt)
    new_summary = summary_response.content

    print(f"已压缩:{len(delete_messages)}条信息")
    print(f"最新摘要: {new_summary}")

    return {
        "summary": new_summary,
        "messages": delete_messages
    }
def should_continue(state: ChatState) -> str:
    last_msg = state["messages"][-1]
    if last_msg.tool_calls or last_msg.invalid_tool_calls:
        return "tools"
    if len(state["messages"]) > 6:
        return "summarize"
    return "end"

workflow = StateGraph(ChatState)

workflow.add_node("agent", agent_node)
workflow.add_node("tools", tool_node)
workflow.add_node("summarize", summarize_node)

workflow.set_entry_point("agent")
workflow.add_conditional_edges(
    "agent",
    should_continue,
    {
        "tools": "tools",
        "summarize": "summarize",
        "end": END
    }
)

workflow.add_edge("tools", "agent")
workflow.add_edge("summarize", END)

# 短期记忆
memory = MemorySaver()
chat_agent = workflow.compile(checkpointer=memory)

def build_system_promt(user_id: str) -> str:
    memories = get_memories(user_id)
    memory_text = ""
    if memories:
        memory_text = "该用户的长期记忆（必须严格遵守）\n"
        for m in memories:
            memory_text += f"[{m['type']},{m['content']}]\n"

    return f"""你是一名专业健身教练。用户当前的第 3 天腿部计划包含：
            - Barbell Full Squat [4x8]
            - Stiff-Legged Barbell Deadlift [4x8]
            - Leg Extensions [3x12]
            {memory_text}
            请根据用户需求，主动调用工具查找平替动作、查动作详情；
            如果用户用自然语言描述模糊需求找新动作，请主动调用 search_exercises_by_meaning 检索；
            如果用户提到伤病、身体不适或讨厌某个动作，请主动调用 save_user_memory 记下来;
            如果用户表示之前的伤病已康复或偏好已改变，请主动调用 forget_user_memory 取消对应旧记忆；
            """

if __name__ == "__main__":
    config_mem = {"configurable": {"thread_id": "room_memory_lifecycle"}}

    print("=== 第 1 轮：告诉教练左膝受伤 ===")
    chat_agent.invoke(
        {
            "messages": [
                SystemMessage(content=build_system_promt(CURRENT_USER_ID)),
                HumanMessage(content="我最近左膝盖有点旧伤，以后腿部训练千万别给我安排腿屈伸器械，记一下。"),
            ]
        },
        config=config_mem,
    )
    print("第 1 轮结束后，数据库生效记忆：", get_memories(CURRENT_USER_ID))

    print("\n=== 第 2 轮：告诉教练左膝完全康复 ===")
    result = chat_agent.invoke(
        {
            "messages": [
                HumanMessage(content="医生刚复查完，说我左膝旧伤已经完全康复了，以后不用再避开腿屈伸了，帮我把之前那条旧伤记忆取消掉吧。"),
            ]
        },
        config=config_mem,
    )
    print("教练第 2 轮回复：", result["last_reply"])
    print("第 2 轮结束后，数据库生效记忆：", get_memories(CURRENT_USER_ID))