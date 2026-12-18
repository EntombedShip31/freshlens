"""质检档案模块（供应商 / 食材分类 / 系统账号）。

来源标注：功能参照「食安慧眼1」；legacy/ 下是逐字复制的 schema.py 与 seed.py。
原项目 db.py / service.py 未引入，演示数据用 AST 从 seed.py 读取，表由 models.py 建立。
"""
import ast
from pathlib import Path

from flask import Blueprint

from extensions import db

LEGACY = Path(__file__).parent / "legacy"
manage_bp = Blueprint("manage", __name__, template_folder="templates",
                      static_folder="static", static_url_path="/manage/static")


def _seed_constant(name):
    """取 legacy/seed.py 中常量的字面值（其顶部 import db，不能直接 import）。"""
    source = (LEGACY / "seed.py").read_text(encoding="utf-8")
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == name:
            return ast.literal_eval(node.value)
    raise RuntimeError(f"legacy/seed.py 缺少 {name}")


def init_manage(user_model):
    """建表、注入账号模型，并在表为空时写入演示数据（幂等）。"""
    from . import views
    from .models import FoodCategory, Supplier

    views.USER = user_model
    db.create_all()
    if Supplier.query.count() == 0:
        db.session.add_all([Supplier(name=i["supplier_name"], contact=i["contact_person"],
                                     phone=i["phone"], address=i["address"])
                            for i in _seed_constant("SUPPLIERS")])
    if FoodCategory.query.count() == 0:
        db.session.add_all([FoodCategory(name=i["category_name"], note=i["remark"])
                            for i in _seed_constant("CATEGORIES")])
    db.session.commit()


from . import views  # noqa: E402,F401  导入即注册路由
