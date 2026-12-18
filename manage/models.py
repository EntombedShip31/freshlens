"""质检档案数据模型。

来源标注：字段参照「食安慧眼1」的 supplier / food_category 表，按 SQLAlchemy 建模。
"""
from datetime import datetime

from extensions import db


class Supplier(db.Model):
    __tablename__ = "supplier"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), nullable=False, unique=True)
    contact = db.Column(db.String(32), default="")
    phone = db.Column(db.String(32), default="")
    address = db.Column(db.String(128), default="")
    created_at = db.Column(db.DateTime, default=datetime.now, index=True)


class FoodCategory(db.Model):
    __tablename__ = "food_category"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(32), nullable=False, unique=True)
    note = db.Column(db.String(128), default="")
    created_at = db.Column(db.DateTime, default=datetime.now)
