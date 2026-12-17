import os

# 1. 指定国内镜像，防止首次下载模型卡住
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
# 新增这一行：模型已缓存到本地，强制离线加载，彻底告别启动联网重试和 SSL 报错
os.environ["HF_HUB_OFFLINE"] = "1"

from sentence_transformers import SentenceTransformer, CrossEncoder
import numpy as np

from app.config import BASE_DIR
from app.tools import EXERCISES_DB, EQUIPMENT_KEYWORDS

#向量库路径
CACHE_PATH = os.path.join(BASE_DIR, "exercise_vectors.npy")

print("正在加载 RAG 向量模型...")
model = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
print("正在加载rerank精排模型...")
reranker = CrossEncoder("BAAI/bge-reranker-base")

#筛选力量动作，和动作字段
RAG_EXERCISES = []
RAG_TEXTS = []

for ex in EXERCISES_DB:
    if ex.get("category","") != "strength" or ex.get("level", "") == "expert":
        continue

    RAG_EXERCISES.append(ex)

    muscles = ", ".join(ex.get("primaryMuscles", []))
    equipment = ex.get("equipment") or "none"
    level = ex.get("level") or ""
    steps = " ".join(ex.get("instructions", []))

    text = f"{ex["name"]}. Muscle: {muscles}. Equipment: {equipment}. Level: {level}. Steps: {steps}"
    RAG_TEXTS.append(text)

# 有缓存就读，无就重算
if os.path.exists(CACHE_PATH):
    print("读取本地向量缓存...")
    EXERCISE_VECTORS = np.load(CACHE_PATH)
else:
    print(f"首次运行：正在把 {len(RAG_TEXTS)} 个动作编码成向量，请稍等...")
    EXERCISE_VECTORS = model.encode(RAG_TEXTS,show_progress_bar=True)
    np.save(CACHE_PATH, EXERCISE_VECTORS)

def get_score(item: dict) -> float:
    return item["score"]
def get_rerank_score(item: dict) -> float:
    return item["rerank_score"]

# 混合检索，器械硬过滤，语义相似度精排
def hybrid_search(
        query: str,
        available_equipment: list[str] | None =None,
        top_k: int = 5,
        use_rerank: bool = True
) -> list[dict]:
    equip_keywords = set()
    if available_equipment:
        for eq in available_equipment:
            equip_keywords.update(EQUIPMENT_KEYWORDS.get(eq.lower(), {eq.lower()}))
    
    query_vec = model.encode(query)
    scores = model.similarity(query_vec, EXERCISE_VECTORS)[0]

    # 硬过率并记录分数
    results = []
    for i in range(len(RAG_EXERCISES)):
        ex = RAG_EXERCISES[i]
        ex_equip = ex.get("equipment", "")

        if equip_keywords and ex_equip.lower() not in equip_keywords:
            continue

        results.append({
            "idx": i,
            "name": ex["name"],
            "equipment": ex_equip,
            "muscle": ex.get("primaryMuscles", []),
            "level": ex.get("level", ""),
            "score": round(float(scores[i]), 4),
        })

    results.sort(key=get_score, reverse=True)

    if not use_rerank or len(results) == 0:
        return results[:top_k]

    #rerank
    candidates = results[:15]
    pairs = []
    for item in candidates:
        doc_text = RAG_TEXTS[item["idx"]]
        pairs.append([query, doc_text])

    rerank_scores = reranker.predict(pairs)

    for i in range(len(candidates)):
        candidates[i]["rerank_score"] = round(float(rerank_scores[i]),4)

    candidates.sort(key=get_rerank_score, reverse=True)

    return candidates[:top_k]

if __name__ == "__main__":
    q = "坐着练的练腿器械，对腰部友好，适合新手"
    print(f"\n提问：{q}")

    print("\n--- 情况 A：不限器械，纯语义检索（关精排）---")
    for item in hybrid_search(q, available_equipment=None, top_k=5, use_rerank=False):
        print(item)

    print("\n--- 情况 B：不限器械，语义检索 + Rerank 精排 ---")
    for item in hybrid_search(q, available_equipment=None, top_k=5, use_rerank=True):
        print(item)

    print("\n--- 情况 C：硬过滤只留 machine + Rerank 精排 ---")
    for item in hybrid_search(q, available_equipment=["machine"], top_k=5, use_rerank=True):
        print(item)