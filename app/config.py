import os
from pathlib import Path
from dotenv import load_dotenv

# 1. 自动定位项目根目录
BASE_DIR = Path(__file__).resolve().parent.parent

# 2. 加载根目录下的 .env
load_dotenv(BASE_DIR / ".env")

# 3. 模型配置
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY")
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_MODEL = "deepseek-flash"

# 4. 数据文件路径
# TODO 2: 仿照上面 BASE_DIR / ".env" 的写法，拼出 data 文件夹下的 exercise_clean.json 路径
DATA_PATH = BASE_DIR / "data" / "exercise_clean.json"

if __name__ == "__main__":
    print("项目根目录:", BASE_DIR)
    print("Key 已读取:", bool(DEEPSEEK_API_KEY))
    print("数据文件存在:", DATA_PATH.exists())