# coding:utf-8
"""
数据库 Schema 定义
食安慧眼 - 食材智能质检系统
"""

SCHEMA = {
    # 用户账号表
    "user": {
        "username": "TEXT",
        "password": "TEXT",
        "role": "TEXT",
        "name": "TEXT",
        "department_id": "INTEGER"
    },
    # 供应商表
    "supplier": {
        "supplier_name": "TEXT NOT NULL",
        "contact_person": "TEXT",
        "phone": "TEXT",
        "address": "TEXT",
        "create_time": "TEXT"
    },
    # 质检人员
    "staff": {
        "staff_name": "TEXT NOT NULL",
        "department": "TEXT",
        "phone": "TEXT",
        "status": "INTEGER"
    },
    # 食材分类
    "food_category": {
        "category_name": "TEXT NOT NULL",
        "remark": "TEXT"
    },
    # 食材检测主记录
    "inspection_record": {
        "batch_no": "TEXT UNIQUE NOT NULL",
        "supplier_id": "INTEGER",
        "category_id": "INTEGER",
        "staff_id": "INTEGER",
        "image_path": "TEXT",
        "model_result": "INTEGER",    # 0新鲜 1变质
        "model_conf": "REAL",         # 模型置信度
        "manual_review": "INTEGER",  # 0确认新鲜 1确认变质 NULL未复核
        "review_comment": "TEXT",
        "inspect_time": "TEXT"
    },
    # AI模型推理日志
    "model_log": {
        "record_id": "INTEGER",
        "model_version": "TEXT",
        "inference_time": "REAL",
        "create_time": "TEXT"
    },
    # 每日预警统计报表
    "alert_stat": {
        "stat_date": "TEXT UNIQUE NOT NULL",
        "total_count": "INTEGER",
        "bad_count": "INTEGER",
        "bad_rate": "REAL"
    }
}
