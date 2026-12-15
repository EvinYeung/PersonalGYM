import os
import sqlite3
from app.config import BASE_DIR
from datetime import datetime

#复用已有向量模型
from app.rag import model

# 在项目根目录下创建.db记忆
DB_PATH = os.path.join(BASE_DIR, "memory.db")

# 初始化
def init_db():
    # 打开，执行，保存，关闭
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS user_memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            memory_type TEXT NOT NULL,
            content TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'active',
            updated_at TEXT NOT NULL
        )
    """)
    # 联合索引
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_uesr_status
        ON user_memories(user_id, status)
    """)
    conn.commit()
    conn.close()

def add_memory(user_id: str, memory_type: str, content: str, sim_threshold: float=0.72):
    """往数据库写入长期记忆"""
    conn = sqlite3.connect(DB_PATH)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # 检查同类似记忆
    cursor = conn.execute(
        """
        SELECT id , content FROM user_memories WHERE user_id = ? and memory_type = ? AND status = 'active'
        """,
        (user_id, memory_type)
    )
    rows = cursor.fetchall()
    if len(rows) > 0:
        old_contents = []
        for row in rows:
            old_contents.append(row[1])

        # 新内容，旧记忆编码
        new_vec = model.encode(content)
        old_vecs = model.encode(old_contents)
        scores = model.similarity(new_vec,old_vecs)[0]

        best_index = 0
        best_score = float(scores[0])
        for i in range(1,len(scores)):
            if float(scores[i]) > best_score:
                best_score = float(scores[i])
                best_index = i

        print(f"记忆查重最高分为:{best_score:.4f} | 旧内容为：{rows[best_index][1]}")

        # 如果相似度超过阈值，就更新原记忆
        if best_score >= sim_threshold:
            best_id = rows[best_index][0]
            conn.execute(
                "UPDATE user_memories SET content = ?, updated_at = ? where id = ?",
                (content, now, best_id)
            )
            conn.commit()
            conn.close()
            return "updated"
    # 没有相似旧记忆，就当作新记忆插入
    conn.execute(
        """
        INSERT INTO user_memories (user_id, memory_type, content, status, updated_at)
        VALUES (?, ?, ?, 'active', ?)
        """,
        (user_id, memory_type, content, now),
    )
    conn.commit()
    conn.close()
    return "inserted"

# 更新记忆
def invalidate_memory(
        user_id: id,
        target_description: str,
        sim_threshold: float = 0.45
) -> str:
    """用户偏好更新时，将旧记忆置为失效"""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = sqlite3.connect(DB_PATH)

    cursor = conn.execute(
        "SELECT id, content FROM user_memories WHERE user_id = ? AND status = 'active'",
        (user_id,),
    )
    rows = cursor.fetchall()
    
    if len(rows) == 0:
        conn.close()
        return "当前没有生效中的旧记忆。"

    old_contents = []
    for row in rows:
        old_contents.append(row[1])

    query_vec = model.encode(target_description)
    old_vecs = model.encode(old_contents)
    scores = model.similarity(query_vec, old_vecs)[0]

    best_idx = 0
    best_score = float(scores[0])
    for i in range(1, len(rows)):
        if float(scores[i]) > best_score:
            best_score = float(scores[i])
            best_idx = i

    best_id = rows[best_idx][0]
    best_content = rows[best_idx][1]
    print(f"  [记忆失效匹配] 最高得分: {best_score:.4f} | 匹配到旧记忆: {best_content}")

    if best_score >= sim_threshold:
        # 将状态置为失效
        conn.execute(
            "UPDATE user_memories SET status = 'inactive', updated_at = ? where id = ?",
            (now, best_id)
        )
        conn.commit()
        conn.close()
        return f"已将旧记忆标记为失效：{best_content}"

    conn.close()
    return "未找到足够匹配的旧记忆，未做修改。"
    
def get_memories(user_id: str) -> list[dict]:
    """根据user_id查询对应用户的长期记忆"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.execute(
        "SELECT memory_type, content, updated_at FROM user_memories WHERE user_id = ? AND status = 'active' ",
        (user_id,)
    )
    #fetchhall()取出查询结果放回列表,每行是元组
    rows = cursor.fetchall()
    conn.close()

    memories = []
    for row in rows:
        item = {
            "type": row[0],
            "content": row[1],
            "updated_at": row[2]
        }
        memories.append(item)
    return memories

if __name__ == "__main__":
    init_db()
    print("=== 1. 连续 3 次用不同措辞写入左膝旧伤 ===")
    print("第 1 次写入结果:", add_memory("user_test", "injury", "左膝有旧伤，避免做腿屈伸动作"))
    print("第 2 次写入结果:", add_memory("user_test", "injury", "左膝盖不稳定有疼痛史，不要安排腿屈伸"))
    print("第 3 次写入结果:", add_memory("user_test", "injury", "左边膝盖受过伤，腿部训练避开腿屈伸器械"))

    print("\n=== 2. 写入一条不相关的偏好 ===")
    print("偏好写入结果:", add_memory("user_test", "dislike", "不喜欢杠铃深蹲，优先固定器械"))

    print("\n=== 3. 查看当前生效记忆（期望只有 2 条，而不是 4 条）===")
    for m in get_memories("user_test"):
        print(f"- [{m['type']}] {m['content']} (更新时间: {m['updated_at']})")

    print("\n=== 4. 模拟用户说“左膝旧伤已经完全康复” ===")
    print(invalidate_memory("user_test", "左膝旧伤已经完全康复"))

    print("\n=== 5. 再次查看当前生效记忆（期望只剩 1 条）===")
    for m in get_memories("user_test"):
        print(f"- [{m['type']}] {m['content']} (更新时间: {m['updated_at']})")