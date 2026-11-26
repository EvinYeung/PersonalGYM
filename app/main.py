from fastapi import FastAPI
from app.schemas import UserProfile
from app.graph import fitness_graph
import json
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse

app = FastAPI(title="PersonalGYM AI Coach")


# 健康检查接口（后端服务标配）
@app.get("/health")
def health_check():
    return {"status": "ok"}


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