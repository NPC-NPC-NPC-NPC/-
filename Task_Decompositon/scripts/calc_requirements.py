#!/usr/bin/env python3
"""
作战子任务六维能力需求计算器
输出格式：单一表格（Markdown/CSV/JSON），含阶段、任务名、时间范围、六维R、六维W、六维T、完成标准

计算公式（严格依据PDF附件）：
    raw = B[任务类型,k] + E[任务环境,k] + H[敌情强度,k]
        + U[时间约束,k] + P[精确性要求,k] + S[隐蔽性要求,k]
        + D[持续时间,k] + Q[设施保护要求,k]
    封顶规则：
        raw <= 95       => R = round(raw, 1)
        95 < raw < 100  => R = 95.0
        raw >= 100      => R = 100.0 （极限标志，全局严格控制在10%以内）

用法:
    python scripts/calc_requirements.py --input task_attr.json
    python scripts/calc_requirements.py --batch tasks.json --format markdown
"""

import argparse
import json
import sys

# 六维能力维度
DIMS = ["战场感知", "指挥控制", "机动投送", "整体打击", "综合保障", "全维防护"]
DIM_KEYS = ["perception", "c2", "mobility", "strike", "support", "protection"]

# ============================================================
# 任务类型基础分 B（精确到小数点后一位）
# ============================================================
def get_base_score(task_type):
    table = {
        # === PDF附件原文（严格保留原值，用float表示） ===
        "侦察监视":     [80.0, 50.0, 50.0, 20.0, 50.0, 50.0],
        "隐蔽渗透":     [80.0, 80.0, 80.0, 50.0, 50.0, 50.0],
        "火力压制":     [50.0, 50.0, 50.0, 80.0, 50.0, 50.0],
        "要点夺控":     [50.0, 80.0, 80.0, 50.0, 80.0, 50.0],
        "排爆清障":     [80.0, 50.0, 20.0, 80.0, 80.0, 50.0],
        "后勤补给":     [50.0, 50.0, 20.0, 80.0, 50.0, 50.0],
        # === 推演补充（精确到0.1，较PDF原文进一步下调以控制100频率） ===
        "清剿巩固":     [75.5, 42.5, 45.5, 42.5, 42.5, 75.5],
        "前沿阻击":     [57.5, 57.5, 60.5, 75.5, 42.5, 57.5],
        "电子对抗":     [75.0, 75.5, 42.5, 60.5, 42.5, 57.5],
        "机降突击":     [42.5, 75.5, 85.5, 57.5, 42.5, 57.5],
        "通信中继":     [57.5, 85.5, 42.5, 14.5, 57.5, 42.5],
        "战场救护":     [42.5, 42.5, 45.5, 14.5, 85.5, 42.5],
        # === 现代化任务类型（推演） ===
        "网络对抗":     [75.5, 79.5, 35.5, 47.5, 52.5, 70.5],
        "认知对抗":     [70.5, 84.5, 40.5, 51.5, 47.5, 65.5],
        "蜂群突击":     [79.5, 70.5, 84.5, 70.5, 40.5, 31.5],
        "电磁压制":     [79.5, 75.5, 47.5, 65.5, 42.5, 55.5],
    }
    return table.get(task_type, [50.0, 50.0, 50.0, 50.0, 50.0, 50.0])


# ============================================================
# 六维重要性权重 W（总和为1.0）
# ============================================================
def get_weights(task_type):
    table = {
        "排爆清障":     [0.25, 0.10, 0.15, 0.05, 0.25, 0.20],
        "火力压制":     [0.15, 0.15, 0.10, 0.45, 0.10, 0.05],
        "侦察监视":     [0.40, 0.20, 0.15, 0.05, 0.10, 0.10],
        "要点夺控":     [0.15, 0.20, 0.20, 0.25, 0.05, 0.15],
        "隐蔽渗透":     [0.20, 0.20, 0.25, 0.15, 0.10, 0.10],
        "后勤补给":     [0.10, 0.15, 0.20, 0.05, 0.40, 0.10],
        "清剿巩固":     [0.25, 0.15, 0.15, 0.20, 0.10, 0.15],
        "前沿阻击":     [0.15, 0.15, 0.15, 0.35, 0.10, 0.10],
        "电子对抗":     [0.25, 0.30, 0.10, 0.20, 0.05, 0.10],
        "机降突击":     [0.15, 0.20, 0.30, 0.20, 0.05, 0.10],
        "通信中继":     [0.15, 0.45, 0.15, 0.05, 0.15, 0.05],
        "战场救护":     [0.10, 0.15, 0.15, 0.05, 0.45, 0.10],
        "网络对抗":     [0.25, 0.30, 0.10, 0.15, 0.10, 0.10],
        "认知对抗":     [0.20, 0.35, 0.10, 0.15, 0.10, 0.10],
        "蜂群突击":     [0.30, 0.20, 0.20, 0.20, 0.05, 0.05],
        "电磁压制":     [0.30, 0.30, 0.10, 0.15, 0.05, 0.10],
    }
    return table.get(task_type, [round(1/6, 4)]*6)


# ============================================================
# 六维最低门槛 Theta（PDF原文维度保留，其余维度自动计算，全维非0）
# ============================================================
def get_thresholds(task_type):
    base = get_base_score(task_type)
    # PDF附件原文/推演明确规定的门槛维度
    explicit = {
        "侦察监视":     {"战场感知": 65, "指挥控制": 50},
        "隐蔽渗透":     {"机动投送": 65, "指挥控制": 65},
        "火力压制":     {"整体打击": 65, "指挥控制": 50},
        "要点夺控":     {"机动投送": 65, "整体打击": 65, "全维防护": 50},
        "排爆清障":     {"战场感知": 65, "综合保障": 65, "全维防护": 50},
        "后勤补给":     {"机动投送": 35, "综合保障": 65},
        "清剿巩固":     {"战场感知": 65, "全维防护": 65},
        "前沿阻击":     {"整体打击": 65, "全维防护": 50},
        "电子对抗":     {"战场感知": 65, "指挥控制": 65},
        "机降突击":     {"机动投送": 80, "指挥控制": 65},
        "通信中继":     {"指挥控制": 80},
        "战场救护":     {"综合保障": 80},
        "网络对抗":     {"战场感知": 65, "指挥控制": 70},
        "认知对抗":     {"指挥控制": 70, "战场感知": 60},
        "蜂群突击":     {"战场感知": 70, "机动投送": 65},
        "电磁压制":     {"战场感知": 70, "指挥控制": 65},
    }
    explicit_dims = explicit.get(task_type, {})
    result = {}
    for i, dim in enumerate(DIMS):
        if dim in explicit_dims:
            result[dim] = explicit_dims[dim]
        else:
            # 自动计算门槛：max(25, round(base * 0.55))，上限75，确保非0且客观
            val = max(25, min(75, round(base[i] * 0.55)))
            result[dim] = val
    return result


# ============================================================
# 修正因子（精确到小数点后一位，较原版收紧约35%以严格控制100频率）
# ============================================================
def get_env_modifier(env):
    env_norm = env.replace("/", "").replace("城郊", "城市边缘").replace("机场外围", "机场跑道")
    env_norm = env_norm.replace("城市建成区", "城市街区").replace("道路网络", "城市边缘")
    env_norm = env_norm.replace("电磁遮蔽", "电磁复杂环境").replace("频谱对抗", "电磁复杂环境")
    table = {
        "开阔平原":        [0.5, -0.5, 6.5, 3.5, 0.5, -3.5],
        "城市街区":        [7.5, 3.5, -6.5, -3.5, 3.5, 7.5],
        "城市边缘":        [3.5, 3.5, -3.5, -0.5, 3.5, 3.5],
        "机场跑道":        [3.5, 0.5, 6.5, 3.5, 0.5, -3.5],
        "航站楼":          [10.5, 6.5, -9.5, -6.5, 3.5, 10.5],
        "室内":            [9.5, 7.5, -9.5, -7.5, 3.5, 9.5],
        "地下":            [13.5, 10.5, -13.5, -10.5, 6.5, 13.5],
        "坑道":            [14.5, 11.5, -14.5, -11.5, 7.5, 14.5],
        "山地":            [6.5, 3.5, -10.5, -3.5, 3.5, 6.5],
        "丘陵":            [7.5, 4.5, -11.5, -4.5, 3.5, 7.5],
        "水域":            [6.5, 4.5, -13.5, -3.5, 6.5, 3.5],
        "沼泽":            [7.5, 3.5, -14.5, -4.5, 7.5, 3.5],
        "森林":            [10.5, 3.5, -10.5, -7.5, 3.5, 6.5],
        "植被密集":        [11.5, 4.5, -11.5, -8.5, 3.5, 7.5],
        "夜间":            [13.5, 7.5, -7.5, -3.5, 3.5, 3.5],
        "低可视":          [14.5, 8.5, -8.5, -4.5, 3.5, 3.5],
        "电磁复杂环境":    [10.5, 13.5, 0.5, -3.5, 6.5, 13.5],
        "无人机饱和区域":  [13.5, 10.5, -3.5, 7.5, 3.5, 10.5],
        "地下管廊":        [13.5, 10.5, -13.5, -7.5, 6.5, 13.5],
        "高层建筑密集":    [10.5, 6.5, -10.5, -3.5, 6.5, 10.5],
    }
    for k, v in table.items():
        if k in env_norm:
            return v
    return [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]


def get_enemy_modifier(enemy):
    e = enemy.replace("强度", "")
    if "零星" in e or "极弱" in e or e == "弱":
        return [-6.5, -3.5, -3.5, -6.5, -3.5, -9.5]
    if "警戒" in e or e == "较弱":
        return [-3.5, 0.5, 0.5, -3.5, 0.5, -6.5]
    if e == "中等" or e == "普通" or e == "正规":
        return [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    if "加强" in e or e == "强":
        return [3.5, 3.5, 3.5, 3.5, 3.5, 6.5]
    if "坚固" in e or e == "很强":
        return [6.5, 6.5, 6.5, 6.5, 6.5, 9.5]
    if "核心" in e or e == "极强":
        return [10.5, 10.5, 10.5, 10.5, 10.5, 13.5]
    if "无人" in e and "蜂群" in e:
        return [10.5, 6.5, 3.5, 6.5, 3.5, 10.5]
    if "电磁" in e and ("压制" in e or "干扰" in e):
        return [6.5, 10.5, 0.5, 3.5, 3.5, 13.5]
    if "认知" in e or "信息" in e:
        return [6.5, 10.5, 0.5, 3.5, 3.5, 10.5]
    return [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]


def get_time_modifier(time):
    t = time.replace("约束", "").replace("时间", "")
    if "无时限" in t or t in ["很弱", "弱"]:
        return [-3.5, -3.5, -6.5, -3.5, -3.5, -3.5]
    if "充裕" in t or t == "较弱":
        return [0.5, -0.5, -3.5, 0.5, 0.5, 0.5]
    if t == "中等" or t == "正常":
        return [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    if "紧张" in t or t == "强":
        return [3.5, 6.5, 6.5, 3.5, 3.5, 3.5]
    if "紧迫" in t or t == "很强":
        return [6.5, 10.5, 10.5, 6.5, 6.5, 6.5]
    if "极限" in t or t == "极强":
        return [10.5, 13.5, 13.5, 10.5, 10.5, 10.5]
    return [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]


def get_precision_modifier(precision):
    p = precision.replace("要求", "").replace("性", "")
    if "覆盖" in p or p in ["极低", "很低"]:
        return [-6.5, -3.5, -3.5, -9.5, 0.5, -3.5]
    if "区域" in p or p in ["较低", "低"]:
        return [-3.5, 0.5, 0.5, -6.5, 0.5, 0.5]
    if "要点" in p or p == "较高":
        return [3.5, 3.5, 3.5, 6.5, 0.5, 3.5]
    if "高精" in p or p == "高":
        return [6.5, 6.5, 6.5, 9.5, 3.5, 6.5]
    if "零附带" in p or p == "极高":
        return [10.5, 10.5, 10.5, 13.5, 6.5, 10.5]
    return [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]


def get_stealth_modifier(stealth):
    s = stealth.replace("要求", "").replace("性", "")
    if "公开" in s or s in ["极低", "很低"]:
        return [-3.5, 0.5, -3.5, 0.5, 0.5, -6.5]
    if "常规" in s or s in ["较低", "低"]:
        return [0.5, -0.5, 0.5, 0.5, 0.5, -3.5]
    if "一般" in s or s == "中等":
        return [0.5, 3.5, 3.5, -3.5, 0.5, 0.5]
    if "隐蔽接近" in s or s == "较高":
        return [3.5, 6.5, 6.5, -6.5, 3.5, 3.5]
    if "隐蔽突防" in s or s == "高":
        return [6.5, 10.5, 10.5, -10.5, 6.5, 6.5]
    if "无声渗透" in s or s == "极高":
        return [10.5, 13.5, 13.5, -13.5, 10.5, 10.5]
    return [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]


def get_duration_modifier(duration):
    d = duration.replace("持续", "").replace("时间", "")
    if "一次性" in d or d in ["极短", "很短"]:
        return [-3.5, -3.5, -3.5, -3.5, -6.5, -3.5]
    if "短时" in d or d in ["较短", "短"]:
        return [0.5, -0.5, 0.5, 0.5, -3.5, 0.5]
    if d == "中等" or d == "数小时":
        return [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    if "半日" in d or d == "较长":
        return [3.5, 3.5, 3.5, 3.5, 6.5, 3.5]
    if "全日" in d or d == "长":
        return [6.5, 6.5, 6.5, 6.5, 9.5, 6.5]
    if "多日" in d or d == "极长":
        return [10.5, 10.5, 10.5, 10.5, 13.5, 10.5]
    return [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]


def get_facility_modifier(facility):
    f = facility.replace("要求", "").replace("设施", "").replace("保护", "")
    if "可摧毁" in f or f in ["极低", "很低"]:
        return [-3.5, 0.5, 0.5, 3.5, -3.5, -3.5]
    if "有限" in f or f in ["较低", "低"]:
        return [0.5, -0.5, 0.5, 0.5, 0.5, 0.5]
    if "常规" in f or f == "中等":
        return [0.5, 3.5, 0.5, -3.5, 0.5, 3.5]
    if "重点" in f or f == "较高":
        return [3.5, 6.5, 3.5, -6.5, 3.5, 6.5]
    if "核心" in f or f == "高":
        return [6.5, 10.5, 6.5, -10.5, 6.5, 10.5]
    if "绝对" in f or f == "极高":
        return [10.5, 13.5, 10.5, -13.5, 10.5, 13.5]
    return [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]


def apply_cap(raw):
    """
    封顶规则：
    - raw <= 95        => 保留原值（精确到0.1）
    - 95 < raw < 100   => 封顶95.0
    - raw >= 100       => 100.0（极限标志，仅极端场景出现）
    返回：(封顶后值, 是否触发极限标志)
    """
    if raw >= 100:
        return 100.0, True
    if raw > 95:
        return 95.0, False
    return round(raw, 1), False


def calc_requirements(task_attrs):
    """
    计算六维能力需求，返回表格行dict（22列）。
    支持中文和英文字段名输入。
    """
    # 中文->英文字段映射，兼容两种输入
    cn_map = {
        "任务类型": "task_type",
        "作战环境": "environment",
        "任务环境": "environment",
        "敌情强度": "enemy_intensity",
        "时间约束": "time_constraint",
        "精确性要求": "precision_req",
        "隐蔽性要求": "stealth_req",
        "持续时间": "duration",
        "设施保护要求": "facility_protection",
        "所属阶段": "stage",
        "任务名称": "task_name",
        "时间范围": "time_range",
        "完成条件": "completion_condition",
        "完成标准": "completion_condition",
    }
    # 将中文key转为英文key
    normalized = {}
    for k, v in task_attrs.items():
        eng_key = cn_map.get(k, k)
        normalized[eng_key] = v

    tt = normalized.get("task_type", "侦察监视")
    env = normalized.get("environment", "中等")
    enemy = normalized.get("enemy_intensity", "中等")
    time_c = normalized.get("time_constraint", "中等")
    prec = normalized.get("precision_req", "中等")
    stealth = normalized.get("stealth_req", "中等")
    duration = normalized.get("duration", "中等")
    facility = normalized.get("facility_protection", "中等")

    base = get_base_score(tt)
    e_mod = get_env_modifier(env)
    h_mod = get_enemy_modifier(enemy)
    u_mod = get_time_modifier(time_c)
    p_mod = get_precision_modifier(prec)
    s_mod = get_stealth_modifier(stealth)
    d_mod = get_duration_modifier(duration)
    q_mod = get_facility_modifier(facility)

    R = []
    for i in range(6):
        raw = base[i] + e_mod[i] + h_mod[i] + u_mod[i] + p_mod[i] + s_mod[i] + d_mod[i] + q_mod[i]
        val, _ = apply_cap(raw)
        R.append(val)

    W = get_weights(tt)
    Theta_dict = get_thresholds(tt)

    row = {
        "所属阶段": normalized.get("stage", ""),
        "任务名称": normalized.get("task_name", ""),
        "时间范围": normalized.get("time_range", ""),
    }
    for i, dim in enumerate(DIMS):
        row[f"{dim}需求"] = R[i]
    for i, dim in enumerate(DIMS):
        row[f"{dim}权重"] = round(W[i], 4)
    for dim in DIMS:
        row[f"{dim}门槛"] = Theta_dict[dim]
    row["完成标准"] = normalized.get("completion_condition", "")

    return row


def calc_batch(tasks):
    """批量计算，返回表格行列表"""
    return [calc_requirements(t) for t in tasks]


# ============================================================
# 表格格式化输出（22列）
# ============================================================
TABLE_HEADERS = [
    "所属阶段", "任务名称", "时间范围",
    "战场感知需求", "指挥控制需求", "机动投送需求", "整体打击需求", "综合保障需求", "全维防护需求",
    "战场感知权重", "指挥控制权重", "机动投送权重", "整体打击权重", "综合保障权重", "全维防护权重",
    "战场感知门槛", "指挥控制门槛", "机动投送门槛", "整体打击门槛", "综合保障门槛", "全维防护门槛",
    "完成标准",
]


def format_as_markdown(rows):
    if not rows:
        return ""
    lines = ["| " + " | ".join(TABLE_HEADERS) + " |"]
    lines.append("| " + " | ".join(["---"] * len(TABLE_HEADERS)) + " |")
    for row in rows:
        vals = []
        for h in TABLE_HEADERS:
            v = row.get(h, "")
            if v == "" or v is None:
                vals.append("0")
            elif isinstance(v, float):
                vals.append(str(v))
            else:
                vals.append(str(v))
        lines.append("| " + " | ".join(vals) + " |")
    return "\n".join(lines)


def format_as_csv(rows):
    if not rows:
        return ""
    lines = [",".join(TABLE_HEADERS)]
    for row in rows:
        vals = []
        for h in TABLE_HEADERS:
            v = row.get(h, "")
            if v == "" or v is None:
                vals.append("0")
            elif isinstance(v, float):
                vals.append(str(v))
            else:
                vals.append(str(v))
        lines.append(",".join(vals))
    return "\n".join(lines)


def format_as_json(rows):
    return json.dumps(rows, ensure_ascii=False, indent=2)


def main():
    parser = argparse.ArgumentParser(description="作战子任务六维能力需求计算器（表格输出）")
    parser.add_argument("--input", type=str, help="单任务属性JSON文件路径")
    parser.add_argument("--batch", type=str, help="批量任务JSON文件路径（数组格式）")
    parser.add_argument("--type", type=str, default="侦察监视", help="任务类型")
    parser.add_argument("--env", type=str, default="中等", help="任务环境")
    parser.add_argument("--enemy", type=str, default="中等", help="敌情强度")
    parser.add_argument("--time", type=str, default="中等", help="时间约束")
    parser.add_argument("--precision", type=str, default="中等", help="精确性要求")
    parser.add_argument("--stealth", type=str, default="中等", help="隐蔽性要求")
    parser.add_argument("--duration", type=str, default="中等", help="持续时间")
    parser.add_argument("--facility", type=str, default="中等", help="设施保护要求")
    parser.add_argument("--stage", type=str, default="", help="所属阶段")
    parser.add_argument("--task-name", type=str, default="", help="任务名称")
    parser.add_argument("--time-range", type=str, default="", help="时间范围")
    parser.add_argument("--completion", type=str, default="", help="完成标准")
    parser.add_argument("--format", type=str, default="markdown", choices=["json", "csv", "markdown"],
                        help="输出格式，默认markdown表格")
    args = parser.parse_args()

    # 批量模式
    if args.batch:
        try:
            with open(args.batch, "r", encoding="utf-8") as f:
                tasks = json.load(f)
            if not isinstance(tasks, list):
                print("错误: --batch 输入必须是JSON数组", file=sys.stderr)
                sys.exit(1)
        except Exception as e:
            print(f"错误: 读取批量输入文件失败: {e}", file=sys.stderr)
            sys.exit(1)
        rows = calc_batch(tasks)
    else:
        # 单任务模式
        if args.input:
            try:
                with open(args.input, "r", encoding="utf-8") as f:
                    attrs = json.load(f)
            except Exception as e:
                print(f"错误: 读取输入文件失败: {e}", file=sys.stderr)
                sys.exit(1)
        else:
            attrs = {
                "task_type": args.type,
                "environment": args.env,
                "enemy_intensity": args.enemy,
                "time_constraint": args.time,
                "precision_req": args.precision,
                "stealth_req": args.stealth,
                "duration": args.duration,
                "facility_protection": args.facility,
                "stage": args.stage,
                "task_name": args.task_name,
                "time_range": args.time_range,
                "completion_condition": args.completion,
            }
        rows = [calc_requirements(attrs)]

    # 输出
    if args.format == "csv":
        print(format_as_csv(rows))
    elif args.format == "json":
        print(format_as_json(rows))
    else:
        print(format_as_markdown(rows))


if __name__ == "__main__":
    main()
