import os
import re
from app.config import BASE_DIR
import streamlit as st
from langchain_core.messages import HumanMessage, SystemMessage

from app.chat_agent import CURRENT_USER_ID, build_system_promt, chat_agent
from app.memory_store import get_memories

IMAGES_DIR = os.path.join(BASE_DIR, "data", "exercises")

# 1. 设置网页标题
st.set_page_config(page_title="PersonalGYM 智能健身教练", layout="wide")
st.title("🏋️ PersonalGYM 智能健身教练")

def show_images_from_text(text: str):
    """从教练回复里提取 .jpg 路径，如果本地存在图片就直接展示出来。"""
    img_paths = re.findall(r"[A-Za-z0-9_-]+/\d+\.jpg", text)

    # 去重，避免同一张示范图重复画两遍
    unique_paths = []
    for p in img_paths:
        if p not in unique_paths:
            unique_paths.append(p)

    # 逐张检查并显示图片
    for p in unique_paths:
        # 空 1：用 os.path.join 把总文件夹 IMAGES_DIR 和单张图片路径 p 拼成完整路径
        full_path = os.path.join(IMAGES_DIR, p)

        if os.path.exists(full_path):
            # 空 2：调用 st.image(...)，把 full_path 传进去显示图片，caption=p，width=280
            st.image(full_path, caption=p, width=280)
        else:
            # 如果路径没对上，在网页上打印一行小提示，方便排查文件夹路径
            st.caption(f"(未在本地找到图片：{full_path})")
            
# 聊天记录和用户房间号
if "chat_history" not in st.session_state:
    st.session_state["chat_history"] = []
if "is_first_turn" not in st.session_state:
    st.session_state["is_first_turn"] = True

# 网页侧边栏
with st.sidebar:
    st.header("🧠 长期记忆库")
    memories = get_memories(CURRENT_USER_ID)
    if len(memories) == 0:
        st.write("暂无长期记忆，在聊天中告诉教练你的伤病或偏好即可自动记住。")
    else:
        for m in memories:
            st.info(f"[{m['type']}] {m['content']}")

# 列出历史记录
for msg in st.session_state["chat_history"]:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg["role"] =="assistant":
            show_images_from_text(msg["content"])

# 底部聊天框
user_input = st.chat_input("输入你的训练问题（例如：今天腰累，帮我换个护腰的坐姿练腿器械）")

if user_input:
    with st.chat_message("user"):
        st.markdown(user_input)
    st.session_state["chat_history"].append({"role": "user", "content": user_input})

    #第一轮附加系统提示词，后续不重复
    if st.session_state["is_first_turn"]:
        send_msgs = [
            SystemMessage(content=build_system_promt(CURRENT_USER_ID)),
            HumanMessage(content=user_input)
        ]
        st.session_state["is_first_turn"] = False
    else:
        send_msgs = [HumanMessage(content=user_input)]

    room_config = {"configurable": {"thread_id": "web_room_1"}}

    # 加载提示组件
    with st.spinner("教练思考中..."):
        result = chat_agent.invoke(
            {"messages": send_msgs},
            config=room_config
        )

    reply = result["last_reply"]

    # 写入教练记忆，并同步侧边栏
    st.session_state["chat_history"].append({"role": "assistant", "content": reply})
    st.rerun()