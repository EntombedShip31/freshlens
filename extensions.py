"""Flask 扩展实例。

app.py 与 manage 蓝图共用同一个 SQLAlchemy 实例，避免模型与路由分处
不同模块时出现循环导入。
"""
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()
