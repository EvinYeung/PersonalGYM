from app.tools import get_exercise_by_name

def check_daily_plans(daily_plan: list) -> list[str]:
#1、防幻觉：虚假动作
#2、防过量：动作过多，总组数过多
#3、防重复：同名动作
    issues: list[str] = []

    seen_names = set()
    for day_plan in daily_plan:
        # 单次训练动作不超过8个
        if len(day_plan.exercises) > 8:
            issues.append(f"第 {day_plan.day} 天动作过多（{len(day_plan.exercises)} 个），请精简到 8 个以内")

        # 单次总组数不超过26组
        total_sets = sum(ex.sets for ex in day_plan.exercises) 
        if total_sets > 26:
            issues.append(f"第 {day_plan.day} 天总组数过高（{total_sets} 组），请控制在 26 组以内")

        for ex in day_plan.exercises:
            if get_exercise_by_name(ex.name) is None:
                issues.append(f"第 {day_plan.day} 天的动作 '{ex.name}' 不在动作库中，必须替换")
            # 防重复
            key = ex.name.lower()
            if key in seen_names:
                issues.append(f"第 {day_plan.day} 天的动作 '{ex.name}' 与前几天重复，请更换动作")
            else:
                seen_names.add(key)

    return issues

if __name__ == "__main__":
    # 用假数据故意埋 3 个雷：瞎编动作、单日 28 组超标、动作跨天重复
    from types import SimpleNamespace

    fake_plans = [
        SimpleNamespace(
            day=1,
            exercises=[
                SimpleNamespace(name="Barbell Squat", sets=4),
                SimpleNamespace(name="超级瞎编飞鸟", sets=3),
            ],
        ),
        SimpleNamespace(
            day=2,
            exercises=[
                SimpleNamespace(name="Barbell Squat", sets=28),
            ],
        ),
    ]

    found = check_daily_plans(fake_plans)
    print(f"共抓出 {len(found)} 个问题：")
    for msg in found:
        print("-", msg)
