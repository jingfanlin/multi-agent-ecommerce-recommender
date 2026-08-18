"""全局配置:路径、模型参数、业务阈值。"""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "outputs"

DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "").strip()
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").strip()
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat").strip()

# 占位符视同未配置,保证脱敏版仓库直接跑 mock 模式
LLM_ENABLED = bool(DEEPSEEK_API_KEY) and DEEPSEEK_API_KEY != "YOUR_DEEPSEEK_API_KEY"

LLM_TIMEOUT = 60
LLM_MAX_RETRIES = 2
LLM_TEMPERATURE = 0.3

MOCK_DATA_SEED = 20260819
BEHAVIOR_DAYS = 30

# ---- 业务阈值(女装牛仔裤类目经验值)----
ROI_BREAKEVEN = 2.0  # 投产比盈亏线
ROI_HEALTHY = 3.0  # 投产比健康线
REFUND_RATE_ALERT = 0.30  # 退款率红线
CONVERSION_RATE_ALERT = 0.02  # 支付转化率下限
GROSS_MARGIN_FLOOR = 0.35  # 毛利率下限

STOCKOUT_DAYS_ALERT = 7  # 售罄天数低于此值触发补货预警
OVERSTOCK_DAYS_ALERT = 90  # 售罄天数高于此值触发清仓预警
SLOW_MOVING_SALES = 5  # 近 30 天销量低于此值视为滞销

RECOMMEND_TOP_N = 5
SIZE_UNAVAILABLE_PENALTY = 0.25  # 用户尺码缺货时的排序降权幅度

# 多路召回融合权重
RECALL_WEIGHTS = {
    "style": 0.35,  # 风格偏好匹配
    "price": 0.25,  # 价格带匹配
    "hot": 0.20,  # 热销度
    "cf": 0.20,  # 协同过滤
}
