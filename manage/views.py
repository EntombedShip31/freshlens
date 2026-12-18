"""质检档案路由：供应商 / 食材分类 / 系统账号。

来源标注：功能参照「食安慧眼1」的供应商与分类管理，按 freshlens 的写法实现。
"""
from flask import abort, flash, redirect, render_template, request, session, url_for
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

from auth import login_required
from extensions import db

from . import manage_bp
from .models import FoodCategory, Supplier

USER = None  # 由 init_manage 注入的 freshlens 账号模型


def _back():
    return redirect(url_for("manage.suppliers_page",
                            keyword=request.form.get("keyword", ""),
                            page=request.form.get("page", 1)))


@manage_bp.route("/suppliers")
@login_required
def suppliers_page():
    keyword = (request.args.get("keyword") or "").strip()
    query = Supplier.query
    if keyword:
        like = f"%{keyword}%"
        query = query.filter(or_(Supplier.name.ilike(like), Supplier.contact.ilike(like),
                                 Supplier.phone.ilike(like), Supplier.address.ilike(like)))
    page = max(1, request.args.get("page", 1, type=int))
    pager = query.order_by(Supplier.id.desc()).paginate(page=page, per_page=10, error_out=False)
    return render_template("suppliers.html", pager=pager, keyword=keyword)


@manage_bp.route("/suppliers/save", methods=["POST"])
@login_required
def supplier_save():
    rid = (request.form.get("id") or "").strip()
    name = (request.form.get("name") or "").strip()
    if not name or len(name) > 64:
        flash("供应商名称不能为空且不超过 64 个字。", "err")
        return _back()
    same = Supplier.query.filter(Supplier.name == name)
    if rid.isdigit():
        same = same.filter(Supplier.id != int(rid))
    if same.first():
        flash(f"供应商「{name}」已存在。", "err")
        return _back()

    fields = {key: (request.form.get(key) or "").strip()
              for key in ("contact", "phone", "address")}
    fields["name"] = name
    item = db.session.get(Supplier, int(rid)) if rid.isdigit() else None
    if rid.isdigit() and item is None:
        abort(404)
    if item:
        for key, value in fields.items():
            setattr(item, key, value)
    else:
        db.session.add(Supplier(**fields))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("保存失败：供应商名称重复。", "err")
        return _back()
    flash(f"供应商「{name}」已保存。", "ok")
    return _back()


@manage_bp.route("/suppliers/<int:rid>/delete", methods=["POST"])
@login_required
def supplier_delete(rid):
    item = db.session.get(Supplier, rid) or abort(404)
    name = item.name
    db.session.delete(item)
    db.session.commit()
    flash(f"供应商「{name}」已删除。", "ok")
    return redirect(url_for("manage.suppliers_page"))


@manage_bp.route("/categories")
@login_required
def categories_page():
    rows = FoodCategory.query.order_by(FoodCategory.id).all()
    return render_template("categories.html", rows=rows)


@manage_bp.route("/categories/save", methods=["POST"])
@login_required
def category_save():
    rid = (request.form.get("id") or "").strip()
    name = (request.form.get("name") or "").strip()
    if not name or len(name) > 32:
        flash("分类名称不能为空且不超过 32 个字。", "err")
        return redirect(url_for("manage.categories_page"))
    same = FoodCategory.query.filter(FoodCategory.name == name)
    if rid.isdigit():
        same = same.filter(FoodCategory.id != int(rid))
    if same.first():
        flash(f"分类「{name}」已存在。", "err")
        return redirect(url_for("manage.categories_page"))

    note = (request.form.get("note") or "").strip()
    item = db.session.get(FoodCategory, int(rid)) if rid.isdigit() else None
    if rid.isdigit() and item is None:
        abort(404)
    if item:
        item.name, item.note = name, note
    else:
        db.session.add(FoodCategory(name=name, note=note))
    db.session.commit()
    flash(f"分类「{name}」已保存。", "ok")
    return redirect(url_for("manage.categories_page"))


@manage_bp.route("/accounts")
@login_required
def accounts_page():
    keyword = (request.args.get("keyword") or "").strip()
    query = USER.query
    if keyword:
        like = f"%{keyword}%"
        query = query.filter(or_(USER.username.ilike(like), USER.role.ilike(like)))
    page = max(1, request.args.get("page", 1, type=int))
    pager = query.order_by(USER.id).paginate(page=page, per_page=8, error_out=False)
    return render_template("accounts.html", pager=pager, users=pager.items, keyword=keyword)


@manage_bp.route("/accounts/save", methods=["POST"])
@login_required
def account_save():
    username = (request.form.get("username") or "").strip()
    role = request.form.get("role") if request.form.get("role") in ("管理员", "检验员") else "检验员"
    password = request.form.get("password") or ""
    password2 = request.form.get("password2") or ""
    keyword = request.form.get("keyword", "")
    page = request.form.get("page", 1)

    def back(msg):
        flash(msg, "err")
        return redirect(url_for("manage.accounts_page", keyword=keyword, page=page))

    if not username or len(username) > 64:
        return back("账号不能为空且不超过 64 个字。")
    if "@" in username:
        return back("本地账号不要包含 @（带 @ 的邮箱账号由回问主站统一管理）。")
    if USER.query.filter(USER.username == username).first():
        return back(f"账号「{username}」已存在。")
    if len(password) < 6 or len(password) > 128:
        return back("密码长度需要在 6 到 128 位之间。")
    if password != password2:
        return back("两次输入的密码不一致。")
    db.session.add(USER(username=username, password_hash=generate_password_hash(password), role=role))
    db.session.commit()
    flash(f"账号「{username}」已创建，角色：{role}。", "ok")
    return redirect(url_for("manage.accounts_page"))


@manage_bp.route("/accounts/<int:uid>/password", methods=["POST"])
@login_required
def account_password(uid):
    user = db.session.get(USER, uid) or abort(404)
    password = request.form.get("password") or ""
    password2 = request.form.get("password2") or ""
    keyword = request.form.get("keyword", "")
    page = request.form.get("page", 1)
    if len(password) < 6 or len(password) > 128:
        flash("新密码长度需要在 6 到 128 位之间。", "err")
    elif password != password2:
        flash("两次输入的新密码不一致。", "err")
    else:
        user.password_hash = generate_password_hash(password)
        db.session.commit()
        flash(f"账号「{user.username}」的密码已重置。", "ok")
    return redirect(url_for("manage.accounts_page", keyword=keyword, page=page))


@manage_bp.route("/accounts/<int:uid>/delete", methods=["POST"])
@login_required
def account_delete(uid):
    user = db.session.get(USER, uid)
    if user is None:
        abort(404)
    elif user.id == session.get("uid") or USER.query.count() <= 1:
        flash("不能删除当前登录账号，且至少保留一个账号。", "err")
    else:
        db.session.delete(user)
        db.session.commit()
        flash(f"账号「{user.username}」已删除。", "ok")
    return redirect(url_for("manage.accounts_page"))
