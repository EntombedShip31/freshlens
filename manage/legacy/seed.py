# coding:utf-8
"""
演示数据初始化
食安慧眼：供应商、质检人员、食材分类、检测记录、模型日志、预警统计
"""
import random
from datetime import date, datetime, timedelta

from db import init_db, insert, query, count
from schema import SCHEMA

random.seed(42)

SUPPLIERS = [
    {"supplier_name": "绿源果蔬", "contact_person": "张三", "phone": "13800001111", "address": "北京市朝阳区"},
    {"supplier_name": "鲜达配送", "contact_person": "李四", "phone": "13800002222", "address": "上海市浦东新区"},
    {"supplier_name": "农丰蔬菜", "contact_person": "王五", "phone": "13800003333", "address": "广州市天河区"},
    {"supplier_name": "佳果直供", "contact_person": "赵六", "phone": "13800004444", "address": "深圳市南山区"},
    {"supplier_name": "惠民生鲜", "contact_person": "孙七", "phone": "13800005555", "address": "成都市武侯区"},
]

STAFFS = [
    {"staff_name": "王验收", "department": "质检部", "phone": "13900001111", "status": 1},
    {"staff_name": "刘质检", "department": "质检部", "phone": "13900002222", "status": 1},
    {"staff_name": "陈抽检", "department": "质检部", "phone": "13900003333", "status": 1},
    {"staff_name": "周复检", "department": "质检部", "phone": "13900004444", "status": 1},
]

CATEGORIES = [
    {"category_name": "叶菜类", "remark": "青菜、菠菜、生菜等"},
    {"category_name": "水果类", "remark": "苹果、香蕉、橙子等"},
    {"category_name": "生鲜肉类", "remark": "猪肉、牛肉、鸡肉等"},
    {"category_name": "水产类", "remark": "鱼类、虾类、贝类等"},
    {"category_name": "豆制品", "remark": "豆腐、豆干、豆皮等"},
]

RESULT_MAP = {0: "新鲜", 1: "变质"}
REVIEW_MAP = {0: "复核确认新鲜", 1: "复核确认变质", None: "未复核"}


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today_str():
    return date.today().strftime("%Y-%m-%d")


def random_batch_no(index: int) -> str:
    return f"BATCH{datetime.now().strftime('%Y%m%d')}{index:04d}"


def random_model_result() -> int:
    # 80%新鲜，20%变质
    return 0 if random.random() < 0.8 else 1


def random_confidence() -> float:
    return round(random.uniform(0.75, 0.99), 4)


def random_inference_time() -> float:
    return round(random.uniform(0.1, 0.5), 4)


def random_review() -> int | None:
    if random.random() < 0.6:
        return random.choice([0, 1])
    return None


def random_comment() -> str:
    comments = [
        "外观正常，无明显腐烂",
        "局部有轻微斑点，建议进一步观察",
        "存在异味，判定不合格",
        "叶片新鲜，符合验收标准",
        "包装完好，质量稳定",
        "表面有腐烂痕迹，已退回",
        "无异常，通过复核",
        "颜色略暗，但不影响使用",
    ]
    return random.choice(comments)


def seed_suppliers():
    if count("supplier") > 0:
        return
    for item in SUPPLIERS:
        item["create_time"] = now_str()
        insert("supplier", item)


def seed_staffs():
    if count("staff") > 0:
        return
    for item in STAFFS:
        insert("staff", item)


def seed_categories():
    if count("food_category") > 0:
        return
    for item in CATEGORIES:
        insert("food_category", item)


def seed_inspection_records(n: int = 20):
    if count("inspection_record") > 0:
        return
    suppliers = query("supplier")
    staffs = query("staff")
    categories = query("food_category")

    for i in range(1, n + 1):
        supplier = random.choice(suppliers)
        staff = random.choice(staffs)
        category = random.choice(categories)

        model_result = random_model_result()
        manual_review = random_review()

        record_id = insert("inspection_record", {
            "batch_no": random_batch_no(i),
            "supplier_id": supplier["id"],
            "category_id": category["id"],
            "staff_id": staff["id"],
            "image_path": f"data/sample_{i}.jpg",
            "model_result": model_result,
            "model_conf": random_confidence(),
            "manual_review": manual_review,
            "review_comment": random_comment() if manual_review is not None else "",
            "inspect_time": now_str(),
        })

        insert("model_log", {
            "record_id": record_id,
            "model_version": "v1.0",
            "inference_time": random_inference_time(),
            "create_time": now_str(),
        })


def seed_alert_stats():
    if count("alert_stat") > 0:
        return
    for offset in range(7):
        stat_date = (date.today() - timedelta(days=offset)).strftime("%Y-%m-%d")
        total = random.randint(15, 40)
        bad = random.randint(1, max(3, int(total * 0.25)))
        bad_rate = round(bad / total, 4)
        insert("alert_stat", {
            "stat_date": stat_date,
            "total_count": total,
            "bad_count": bad,
            "bad_rate": bad_rate,
        })


def seed_users():
    if count("user") > 0:
        return
    insert("user", {"username": "admin", "password": "123456", "role": "超级管理员", "name": "系统管理员"})
    insert("user", {"username": "qc", "password": "123456", "role": "质检管理员", "name": "质检负责人"})
    insert("user", {"username": "viewer", "password": "123456", "role": "查看人员", "name": "普通查看员"})


def init_all():
    print("正在初始化数据库表...")
    init_db(SCHEMA)
    print("正在初始化账号...")
    seed_users()
    print("正在生成供应商数据...")
    seed_suppliers()
    print("正在生成质检人员数据...")
    seed_staffs()
    print("正在生成食材分类数据...")
    seed_categories()
    print("正在生成检测记录与模型日志...")
    seed_inspection_records(n=20)
    print("正在生成预警统计数据...")
    seed_alert_stats()
    print("✅ 食安慧眼演示数据初始化完成")


if __name__ == "__main__":
    init_all()
