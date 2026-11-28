import json
from app.config import DATA_PATH

with open(DATA_PATH, "r", encoding="utf-8") as f:
    EXERCISES_DB = json.load(f)


MUSCLE_TAGS = {
    "chest": {"chest"},
    "back": {"lats", "middle back", "lower back", "traps"},
    "legs": {"quadriceps", "glutes", "hamstrings", "calves", "adductors", "abductors"},
    "shoulders": {"shoulders"},
    "arms": {"biceps", "triceps", "forearms"},
    "core": {"abdominals"},
}

EQUIPMENT_KEYWORDS = {
    "barbell": {"barbell", "e-z curl bar"},
    "dumbbell": {"dumbbell"},
    "machine": {"machine"},
    "cable": {"cable"},
    "bodyweight": {"body only"},
}

def search_exercises(
    available_equipment: list[str],
    target_muscles: list[str] | None = None,
) -> list[dict]:
    # 1. 把粗粒度肌群展开成数据库里的细粒度标签集合
    expanded_muscles = set()
    if target_muscles:
        for m in target_muscles:
            expanded_muscles.update(MUSCLE_TAGS.get(m.lower(), {m.lower()}))

    # 2. 把器械偏好展开成关键词集合
    equip_keywords = set()
    for eq in available_equipment:
        equip_keywords.update(EQUIPMENT_KEYWORDS.get(eq.lower(), {eq.lower()}))

    def _filter(use_equipment: bool) -> list[dict]:
        matched = []
        for ex in EXERCISES_DB:
            # 过滤非力量训练
            if ex["category"] != "strength":
                continue
            # 过滤专家级动作
            if ex["level"] == "expert":
                continue
            # 肌群匹配：转小写后判断集合是否有交集
            ex_muscles = {m.strip().lower() for m in ex["primaryMuscles"]}
            if expanded_muscles and not (expanded_muscles & ex_muscles):
                continue

            # 器械匹配：只要动作所需器械里【包含】任意一个偏好器械关键词即可
            # 这样 "Dumbbell" + "Flat Bench" 就能被 "dumbbell" 命中
            if use_equipment and equip_keywords:
                if ex["equipment"] not in equip_keywords:
                    continue

            matched.append({
                "name": ex["name"],
                "equipment": ex["equipment"],
                "muscle": ex["primaryMuscles"],
                "level": ex["level"],
                "mechanic": ex["mechanic"]
            })
        return matched

    # 3. 先严格按【肌群 + 器械】筛选
    results = _filter(use_equipment=True)

    # 4. 工程降级（Fallback）：如果筛出来太少（比如 < 3 个），放宽器械限制，只按肌群筛
    if len(results) < 3:
        print(f"  [降级] 严格筛选仅找到 {len(results)} 个动作，已放宽器械限制...")
        results = _filter(use_equipment=False)

    return results

def get_exercise_by_name(name: str):
    for ex in EXERCISES_DB:
        if name == ex["name"]:
            return ex
    return None

def find_alternative_exercises(
        exercise_name: str,
        available_equipment: list[str] | None = None,
        limit: int=5,
) -> list[dict]:
    # 检查原动作, 查询失败也返回列表
    original = get_exercise_by_name(exercise_name)
    if original is None:
        return []

    # 提取目标肌群
    main_muscle = original["primaryMuscles"][0]
    alternatives = []

    for ex in EXERCISES_DB:
        # 跳过非力量动作，跳过高难动作
        if ex["category"] != "strength" or ex["level"] == "expert":
            continue
        # 跳过自身
        if ex["name"] == original["name"]:
            continue
        # 跳过目标肌群不匹配
        if main_muscle not in ex["primaryMuscles"]:
            continue
        # 跳过器械不匹配
        if available_equipment and ex["equipment"] not in available_equipment:
            continue

        alternatives.append({
            "name": ex["name"],
            "equipment": ex["equipment"],
            "muscle": ex["primaryMuscles"],
            "level": ex["level"],
            "mechanic": ex["mechanic"],
        })
    return alternatives[:limit]

if __name__ == "__main__":
    res = search_exercises(available_equipment=["dumbbell"], target_muscles=["back"])
    print("哑铃练背数量:", len(res))
    print("第 1 个候选:", res[0])

    detail = get_exercises_by_name("Pullups")
    print("详情校验:", detail["name"], "| 图片:", detail["images"])