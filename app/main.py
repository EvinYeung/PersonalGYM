import asyncio
import json

from fastapi import FastAPI
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel

from app.chat_agent import CURRENT_USER_ID, build_system_promt, chat_agent
from app.graph import fitness_graph
from app.memory_store import get_memories
from app.schemas import UserProfile

app = FastAPI(title="PersonalGYM AI Coach")

# 记录已有系统提示词的room
started_threads: set[str] = set()

# 翻译langgraph节点为前端可读
STEP_LABELS = {
    "agent": "教练已完成一轮思考",
    "tools": "已调用外部工具查询动作库/记忆",
    "summarize": "已自动压缩历史对话摘要"
}

def format_sse(payload: dict) -> str:
    """把字典转换为标准的SSE数据格式,两个换行代表一条消息结束: data: {...}\n\n"""
    data_str = json.dumps(payload, ensure_ascii=False)
    return f"data: {data_str}\n\n"

class ChatRequest(BaseModel):
    message: str
    thread_id: str = "web_room_1"
    user_id: str = CURRENT_USER_ID

# 健康检查接口（后端服务标配），异步async，通过await来调度执行
@app.get("/health")
async def health_check():
    return {"status": "ok"}

# 查询用户长期记忆（用 to_thread 把 SQLite 同步读库放到线程池）
@app.get("/memories/{user_id}")
async def list_memories(user_id: str):
    memories = await asyncio.to_thread(get_memories,user_id)
    return {
        "user_id": user_id,
        "memories": memories
    }

#SSE流式接口，分阶段推送思考/工具调度，回复
@app.post("/chat/stream")
async def chat_stream(req: ChatRequest):
    #判断是否为新对话，是否需要系统提示词
    is_first_turn = req.thread_id not in started_threads
    if is_first_turn:
        send_msgs=[
            SystemMessage(content=build_system_promt(req.user_id)),
            HumanMessage(content=req.message)
        ]
    else:
        send_msgs=[HumanMessage(content=req.message)]

    room_config = {"configurable": {"thread_id": req.thread_id}}

    async def event_generator():
        # 开始前推送提示
        yield format_sse({"type": "status", "content": "🚀 已连接教练服务，正在结合长期记忆分析..."})

        final_reply = ""
        #iter将streamd的流式输出（迭代输出对象）转换为迭代器
        try:
            # 把同步的 LangGraph 流变成“按一下走一步”的遥控器
            it = iter(
                chat_agent.stream(
                    {"messages": send_msgs},
                    config=room_config,
                    stream_mode="updates",
                )
            )

            while True:
                #next()迭代读取
                chunk = await asyncio.to_thread(next,it,None)
                if chunk is None:
                    break
                for node_name, state_update in chunk.items():
                    label = STEP_LABELS.get(node_name, f"⚙️ 已完成步骤：{node_name}")
                    yield format_sse({"type": "status", "content": label})

                    # 如果这一步产出了教练的回复文字，就存下来作为最终回复
                    if isinstance(state_update, dict) and state_update.get("last_reply"):
                        final_reply = state_update["last_reply"]

            # 第一轮结束后将这个对话房间标记为“已初始化”
            if is_first_turn:
                started_threads.add(req.thread_id)

            # 把回复通过format_sse推给前端
            yield format_sse({
                "type": "reply",
                "content": final_reply
            })

        #常规异常基类（不包含 SystemExit、KeyboardInterrupt 等)
        except Exception as e:
            yield format_sse({"type": "error", "content": f"后端执行出错：{str(e)}"})
    return StreamingResponse(event_generator(), media_type="text/event-stream")

# TODO 1: 给下面这个函数加上 POST 路由装饰器，路径设为 "/plan"
@app.post("/plan")
def create_plan(user: UserProfile):
    # TODO 2: 调用 fitness_graph.invoke(...)，传入初始状态字典并存到 result 里
    result = fitness_graph.invoke({"user": user, "weekly_plan": None, "daily_plans": []})

    # TODO 3: 返回字典，包含 "weekly_plan" 和 "daily_plans" 两个键，值从 result 中取出
    return {
        "weekly_plan": result["weekly_plan"],
        "daily_plans": result["daily_plans"],
    }

@app.post("/plan/stream")
def create_plan_stream(user: UserProfile):
    def event_generator():
        for chunk in fitness_graph.stream({"user": user, "weekly_plan": None, "daily_plans": []}):
            data_str = json.dumps(jsonable_encoder(chunk), ensure_ascii=False)
            yield f"data: {data_str}\n\n"

    return StreamingResponse(event_generator(),media_type="text/event-stream")