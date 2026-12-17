import json
import os
import re

import requests
import streamlit as st

from app.config import BASE_DIR

# 后端 FastAPI 服务地址（不再直接导入 chat_agent / memory_store）
API_BASE_URL = "http://127.0.0.1:8000"
USER_ID = "user_001"
THREAD_ID = "web_room_1"

# 本地动作示范图目录
IMAGES_DIR = os.path.join(BASE_DIR, "data", "exercises")

st.set_page_config(page_title="PersonalGYM 智能健身教练", layout="wide")
st.title("🏋️ PersonalGYM 智能健身教练")


def show_images_from_text(text: str):
    """从教练回复里提取 .jpg 路径，如果本地存在图片就直接展示出来。"""
    img_paths = re.findall(r"[A-Za-z0-9_-]+/\d+\.jpg", text)

    unique_paths = []
    for p in img_paths:
        if p not in unique_paths:
            unique_paths.append(p)

    for p in unique_paths:
        full_path = os.path.join(IMAGES_DIR, p)
        if os.path.exists(full_path):
            st.image(full_path, caption=p, width=280)
        else:
            st.caption(f"（未在本地找到图片：{full_path}）")


def fetch_memories(user_id: str) -> tuple[list[dict], str | None]:
    """通过 HTTP GET 接口从后端拉取生效中的长期记忆。"""
    try:
        # 空 1：用 requests 的 get 方法请求后端记忆接口
        resp = requests.get(f"{API_BASE_URL}/memories/{user_id}", timeout=5)
        resp.raise_for_status()
        return resp.json().get("memories", []), None
    except requests.exceptions.RequestException as e:
        return [], f"无法连接后端服务（请先启动 uvicorn）：{e}"


if "chat_history" not in st.session_state:
    st.session_state["chat_history"] = []

# 左侧边栏：通过后端接口实时读取长期记忆
with st.sidebar:
    st.header("🧠 长期记忆库")
    memories, mem_err = fetch_memories(USER_ID)
    if mem_err:
        st.error(mem_err)
    elif len(memories) == 0:
        st.write("暂无长期记忆，在聊天中告诉教练你的伤病或偏好即可自动记住。")
    else:
        for m in memories:
            st.info(f"[{m['type']}] {m['content']}")

# 把历史聊天记录画在屏幕上
for msg in st.session_state["chat_history"]:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg["role"] == "assistant":
            show_images_from_text(msg["content"])

# 底部输入框
user_input = st.chat_input("输入你的训练问题（例如：今天腰累，帮我换个护腰的坐姿练腿器械）")

if user_input:
    with st.chat_message("user"):
        st.markdown(user_input)
    st.session_state["chat_history"].append({"role": "user", "content": user_input})

    reply = ""
    err_msg = ""

    # 用 st.status 实时展示后端推过来的 SSE 进度条
    with st.status("正在连接教练后端服务...", expanded=True) as status_box:
        try:
            # 空 2：开启流式接收，把 stream 参数设为 True（否则会等全部生成完才返回）
            with requests.post(
                f"{API_BASE_URL}/chat/stream",
                json={
                    "message": user_input,
                    "thread_id": THREAD_ID,
                    "user_id": USER_ID,
                },
                stream=True,
                timeout=(5, 120),
            ) as resp:
                resp.raise_for_status()
                resp.encoding = "utf-8"

                for line in resp.iter_lines(decode_unicode=True):
                    if not line or not line.startswith("data: "):
                        continue

                    # 空 3：切掉开头 "data: " 这 6 个字符，把剩下的 JSON 字符串转成字典
                    payload = json.loads(line[6:])
                    msg_type = payload.get("type")
                    content = payload.get("content", "")

                    if msg_type == "status":
                        status_box.write(content)
                    elif msg_type == "reply":
                        reply = content
                    elif msg_type == "error":
                        err_msg = content

            if err_msg:
                status_box.update(label="教练服务返回错误", state="error")
            else:
                status_box.update(label="处理完成", state="complete")

        except requests.exceptions.RequestException as e:
            err_msg = f"请求后端接口失败：{e}"
            status_box.update(label="连接后端失败", state="error")

    if err_msg:
        st.error(err_msg)
    elif reply:
        st.session_state["chat_history"].append({"role": "assistant", "content": reply})
        st.rerun()
