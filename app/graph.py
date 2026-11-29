import json
from typing import List, Optional, TypedDict

from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph, END

from app.mcp_client import call_mcp_tool_sync
from app.reviewer import check_daily_plans

# TODO 1: 补全跨文件导入
from app.config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL
from app.schemas import UserProfile, WeeklyPlan, DailyWorkoutPlan
from app.tools import search_exercises, get_exercise_by_name



# TODO 2: 用上面导入的配置变量初始化 llm（不再明文写 key 和 url）
llm = ChatOpenAI(
    model_name=DEEPSEEK_MODEL,
    temperature=0.3,
    api_key=DEEPSEEK_API_KEY,
    base_url=DEEPSEEK_BASE_URL,
)


class FitnessState(TypedDict):
    user: UserProfile
    weekly_plan: Optional[WeeklyPlan]
    daily_plans: List[DailyWorkoutPlan]
    # review
    review_issues : list[str]
    retry_count: int


# 把你之前带 used_exercises 短期记忆的 weekly_plan_node 和 daily_plan_node 复制到这里
def weekly_plan_node(state: FitnessState):
    user = state["user"]
    weekly_llm = llm.with_structured_output(WeeklyPlan, method="json_mode")

    # 关键：把 user 的真实数据用 f-string 塞进 Prompt！
    prompt = f"""
    你是一名专业健身教练，请根据以下用户信息制定 7 天训练分化计划：
    - 用户信息：{user.model_dump()}
    要求：只安排每天的目标肌群、主要器械和是否休息日，不要安排具体动作。
    """
    prompt += "\n请只输出符合以下结构的 JSON：\n"
    prompt += json.dumps(WeeklyPlan.model_json_schema(), ensure_ascii=False)
    plan = weekly_llm.invoke(prompt)
    return {"weekly_plan": plan} # 返回字典

def daily_plan_node(state: FitnessState):
    weekly_plan = state["weekly_plan"]
    daily_llm = llm.with_structured_output(DailyWorkoutPlan, method="json_mode")

    # 提取上一轮的问题
    review_issues = state.get("review_issues", [])
    feedback_block = ""
    if review_issues:
        feedback_block = "\n【上一次生成的计划未通过质检，本次必须修正以下问题】：\n" + "\n".join(review_issues)
    daily_plans = []

    # 使用过的动作
    used_exercises = []
    for daily_split in weekly_plan.schedule:
        if daily_split.is_rest_day:
            continue

        # 使用mcp调用 search_exercises 工具，获取可用器械和目标肌群的动作候选列表
        candidates = call_mcp_tool_sync(
            "tool_search_exercises",
            {
            "available_equipment":daily_split.preferred_equipment,
            "target_muscles":daily_split.target_muscles
            }
        )

        # 过滤已使用过的动作
        candidates = [c for c in candidates if c["name"].lower() not in used_exercises]

        print(f"第 {daily_split.day} 天 | 目标: {daily_split.target_muscles} | 筛出候选动作: {len(candidates)} 个")

        daily_prompt = f"""
        你是一名专业健身教练，请为第 {daily_split.day} 天制定具体训练日计划：
        - 当天目标肌群：{daily_split.target_muscles}
        - 当天训练重点：{daily_split.note}
        - 当天偏好器械：{daily_split.preferred_equipment}
        - 之前安排过的训练动作： {used_exercises}
        {feedback_block}
        - 候选动作库（只能从以下动作中挑选）：
        {json.dumps(candidates, ensure_ascii=False)}

        请为选中的动作安排合理的组数、次数和组间休息时间。
        严格限制：单日动作数量不超过 8 个，单日总组数不超过 26 组
        """
        daily_prompt += "\n请只输出符合以下结构的 JSON：\n"
        daily_prompt += json.dumps(DailyWorkoutPlan.model_json_schema(), ensure_ascii=False)
        daily_plan = daily_llm.invoke(daily_prompt)
        daily_plans.append(daily_plan)

        for ex in daily_plan.exercises:
            used_exercises.append(ex.name.lower())

    return {"daily_plans": daily_plans}

# 质检节点
def review_node(state: FitnessState):
    issues = check_daily_plans(state["daily_plans"])
    retry_count = state.get("retry_count", 0)

    if issues:
        print(f"\n[质检未通过] 发现 {len(issues)} 个问题：")
        for msg in issues:
            print(" -", msg)
        return {"review_issues": issues, "retry_count": retry_count + 1}

    print("\n[质检通过] 计划零缺陷，准备输出！")
    return {"review_issues": [], "retry_count": retry_count}

# 判断函数
def should_retry(state: FitnessState) -> str:
    issues = state.get("review_issues",[])
    retry_count = state.get("retry_count", 0)

    if issues and retry_count <= 2:
        print(f"🔄 正在打回重写（第 {retry_count} 次重试）...\n")
        return "retry"
    if issues and retry_count > 2:
        print("⚠️ 已达到最大重试次数（2 次），兜底放行当前计划。")
    return "pass"

    

# 组装并编译状态图
workflow = StateGraph(FitnessState)
workflow.add_node("weekly", weekly_plan_node)
workflow.add_node("daily", daily_plan_node)
workflow.add_node("review", review_node)

workflow.set_entry_point("weekly")
workflow.add_edge("weekly", "daily")
workflow.add_edge("daily", "review")

workflow.add_conditional_edges(
    "review",
    should_retry,
    {
        "retry": "daily",
        "pass": END
    }
)

fitness_graph = workflow.compile()


if __name__ == "__main__":
    user = UserProfile(
        weight=70.0,
        height=175.0,
        goal="hypertrophy",
        age=25,
        available_equipment=["barbell", "dumbbell", "machine"],
    )

    # TODO 3: 调用 fitness_graph.invoke(...)，传入初始状态字典并存到 result 里
    result = fitness_graph.invoke({"user": user, "weekly_plan": None, "daily_plans": []})

    print("\n=== 周计划总结 ===")
    print(result["weekly_plan"].summary)
    for daily in result["daily_plans"]:
        print(f"\n--- 第 {daily.day} 天（目标：{', '.join(daily.target_muscles)}）---")
        for ex in daily.exercises:
            detail = get_exercise_by_name(ex.name)
            img_tag = detail["images"][0] if detail and detail["images"] else "无图"
            print(f"  • {ex.name} [{ex.sets}x{ex.reps}] | 图: {img_tag}")