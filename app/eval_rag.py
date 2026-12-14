import time
from app.rag import hybrid_search

# 10 道模拟用户真实提问的测试题，每道题都标好了“期望命中的动作名单”
TEST_CASES = [
    {
        "query": "坐着练的练腿器械，对腰部友好，适合新手",
        "equipment": None,
        "expected": ["Leg Press", "Seated Leg Curl", "Leg Extensions", "Thigh Adductor"],
    },
    {
        "query": "哑铃上斜推胸，主要刺激上胸",
        "equipment": ["dumbbell"],
        "expected": ["Incline Dumbbell Press", "Dumbbell Bench Press"],
    },
    {
        "query": "单手哑铃划船练背",
        "equipment": ["dumbbell"],
        "expected": ["One-Arm Dumbbell Row"],
    },
    {
        "query": "坐着举哑铃推肩，练肩部",
        "equipment": ["dumbbell"],
        "expected": ["Seated Dumbbell Press", "Arnold Dumbbell Press"],
    },
    {
        "query": "站姿提踵练小腿",
        "equipment": None,
        "expected": ["Standing Barbell Calf Raise", "Standing Dumbbell Calf Raise", "Standing Calf Raises"],
    },
    {
        "query": "俯卧器械腿弯举，练大腿后侧腘绳肌",
        "equipment": ["machine"],
        "expected": ["Lying Leg Curls", "Seated Leg Curl"],
    },
    {
        "query": "牧师凳弯举练肱二头肌",
        "equipment": None,
        "expected": ["Preacher Curl", "Machine Preacher Curls"],
    },
    {
        "query": "反向飞鸟练肩部后束，改善圆肩",
        "equipment": None,
        "expected": ["Reverse Flyes"],
    },
    {
        "query": "哑铃后撤箭步蹲，练臀腿减少膝盖压力",
        "equipment": ["dumbbell"],
        "expected": ["Dumbbell Rear Lunge", "Dumbbell Lunges"],
    },
    {
        "query": "器械卷腹练腹肌",
        "equipment": ["machine"],
        "expected": ["Ab Crunch Machine"],
    },
]


def evaluate(use_rerank: bool):
    """跑完所有测试题，统计第 1 名命中率、前 5 名命中率和平均耗时。"""
    hit_at_1 = 0
    hit_at_5 = 0
    total = len(TEST_CASES)

    start = time.time()

    for case in TEST_CASES:
        # 空 1：调用 hybrid_search，依次传入 case["query"]、case["equipment"]，top_k=5，use_rerank=use_rerank
        results = hybrid_search(
            case["query"],
            available_equipment=case["equipment"],
            top_k=5,
            use_rerank=use_rerank,
        )

        # 检查第 1 名是否命中
        if len(results) > 0:
            top1_name = results[0]["name"]
            # 空 2：如果 top1_name 在 case["expected"] 列表里，就把 hit_at_1 加 1
            if top1_name in case["expected"]:
                hit_at_1 += 1

        # 检查前 5 名里有没有命中（命中一个就 break 停止检查这道题）
        for item in results:
            if item["name"] in case["expected"]:
                hit_at_5 += 1
                break

    total_time = time.time() - start
    avg_time = total_time / total

    rate_1 = hit_at_1 / total
    # 空 3：照着上一行，算出前 5 名命中率 rate_5
    rate_5 = hit_at_5 / total

    mode_name = "混合检索 + Rerank 精排" if use_rerank else "纯向量检索（关 Rerank）"
    print(f"【{mode_name}】")
    print(f"  Hit@1（首条命中率）: {hit_at_1}/{total} ({rate_1:.1%})")
    print(f"  Hit@5（前 5 命中率）: {hit_at_5}/{total} ({rate_5:.1%})")
    print(f"  单次平均耗时       : {avg_time:.3f} 秒\n")


if __name__ == "__main__":
    print("=== 开始运行 RAG 自动化对比评测 ===\n")
    evaluate(use_rerank=False)
    evaluate(use_rerank=True)