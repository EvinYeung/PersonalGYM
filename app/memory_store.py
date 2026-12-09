import os
import sqlite3
from app.config import BASE_DIR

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
            content TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()

def add_memory(user_id: str, memory_type: str, content: str):
    """往数据库写入长期记忆"""
    conn = sqlite3.connect(DB_PATH)

    # 检查重复记忆
    cursor = conn.execute(
        "SELECT id FROM user_memories WHERE user_id = ? and memory_type = ? and content = ?",
        (user_id, memory_type,content)
    )
    exists = cursor.fetchone()
    if exists is not None:
        conn.close()
        return 
    
    conn.execute(
        "INSERT INTO user_memories (user_id, memory_type, content) VALUES (?,?,?)",
        (user_id, memory_type, content)
    )
    conn.commit()
    conn.close()

def get_memories(user_id: str) -> list[dict]:
    """根据user_id查询对应用户的长期记忆"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.execute(
        "SELECT memory_type, content FROM user_memories WHERE user_id = ?",
        (user_id,)
    )
    #fetchhall()取出查询结果放回列表,每行是元组
    rows = cursor.fetchall()
    conn.close()

    memories = []
    for row in rows:
        item = {
            "type": row[0],
            "content": row[1]
        }
        memories.append(item)
    return memories

if __name__ == "__main__":
    init_db()
    add_memory("user_001", "injury", "腰部容易疲劳，避免大重量轴向压迫")
    add_memory("user_001", "dislike", "不喜欢 Barbell Full Squat，优先腿部器械")

    all_memories = get_memories("user_001")
    print(f"共读出 {len(all_memories)} 条长期记忆：")
    for m in all_memories:
        print(f"- [{m['type']}] {m['content']}")
