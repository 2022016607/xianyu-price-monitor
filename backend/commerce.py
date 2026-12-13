"""Course-project additions: explicit transaction state machine and matching."""
from datetime import datetime
from fastapi import HTTPException
from sqlalchemy import case, func, or_
from sqlalchemy.orm import Session
from . import models as m


def lock_post(db: Session, post_id: int):
    post = db.query(m.Post).filter_by(id=post_id).populate_existing().with_for_update().first()
    if post is None:
        raise HTTPException(404, "商品不存在")
    return post


def create_order(db: Session, post_id: int, buyer_id: int):
    post = lock_post(db, post_id)
    if post.owner_id == buyer_id:
        raise HTTPException(400, "不能购买自己的商品")
    if post.post_type == m.Post.PostTypeEnum.buy:
        raise HTTPException(400, "求购帖不能下单，请选择匹配的出售商品")
    if post.status != m.Post.StatusEnum.available:
        raise HTTPException(409, "商品已锁定、售出或下架，请刷新")
    order = m.Transaction(
        post_id=post.id, active_post_id=post.id, seller_id=post.owner_id,
        buyer_id=buyer_id, agreed_price=post.price, product_title=post.title,
        status=m.Transaction.State.pending,
    )
    post.status = m.Post.StatusEnum.reserved
    db.add(order)
    db.commit()  # One commit for both the reservation and the order.
    db.refresh(order)
    return order


def change_order(db: Session, order_id: int, user_id: int, action: str):
    ref = db.query(m.Transaction.post_id).filter_by(id=order_id).first()
    if ref is None:
        raise HTTPException(404, "订单不存在")
    # All operations acquire locks in the same order: product, then transaction.
    post = lock_post(db, ref.post_id)
    order = db.query(m.Transaction).filter_by(id=order_id).populate_existing().with_for_update().one()
    if user_id not in (order.buyer_id, order.seller_id):
        raise HTTPException(403, "只有交易双方可以操作")
    if action == "cancel":
        if order.status == m.Transaction.State.cancelled:
            return order
        if order.status != m.Transaction.State.pending:
            raise HTTPException(409, "已完成的交易不能取消")
        if order.buyer_confirmed or order.seller_confirmed:
            raise HTTPException(409, "已有一方确认交付，不能直接取消，请双方核实后完成交易")
        order.status = m.Transaction.State.cancelled
        order.cancelled_at = datetime.utcnow()
        order.active_post_id = None
        post.status = m.Post.StatusEnum.available
    else:
        if order.status == m.Transaction.State.completed:
            return order
        if order.status != m.Transaction.State.pending:
            raise HTTPException(409, "已取消的订单不能确认")
        if user_id == order.buyer_id:
            order.buyer_confirmed = True
        else:
            order.seller_confirmed = True
        if order.buyer_confirmed and order.seller_confirmed:
            order.status = m.Transaction.State.completed
            order.completed = True
            order.completed_at = datetime.utcnow()
            post.status = m.Post.StatusEnum.sold
            # Atomic increments; consistent user lock order across transactions.
            for uid in sorted((order.buyer_id, order.seller_id)):
                db.query(m.User).filter_by(id=uid).update(
                    {m.User.success_trades: m.User.success_trades + 1}, synchronize_session=False
                )
    db.commit()
    db.refresh(order)
    return order


def matching(db: Session, wanted_id: int, skip: int, limit: int):
    wanted = db.get(m.Post, wanted_id)
    if not wanted or wanted.post_type != m.Post.PostTypeEnum.buy:
        raise HTTPException(404, "求购帖不存在")
    if wanted.status != m.Post.StatusEnum.available:
        raise HTTPException(409, "求购帖已关闭")
    query = db.query(m.Post).filter(
        m.Post.post_type.in_([m.Post.PostTypeEnum.sell, m.Post.PostTypeEnum.free]),
        m.Post.status == m.Post.StatusEnum.available,
        m.Post.category_id == wanted.category_id,
        m.Post.campus_id == wanted.campus_id,
        m.Post.owner_id != wanted.owner_id,
        m.Post.price >= (wanted.price_min or 0),
        m.Post.price <= wanted.price,
    )
    return {"posts": query.order_by(m.Post.price, m.Post.id).offset(skip).limit(limit).all(),
            "total": query.count()}


def supply_demand(db: Session, campus_id: int | None):
    # Aggregate each relation before joining, avoiding multiplicative counts.
    posts = db.query(
        m.Post.category_id.label("category_id"),
        func.sum(case((m.Post.post_type == m.Post.PostTypeEnum.buy, 1), else_=0)).label("demand"),
        func.sum(case((m.Post.post_type.in_([m.Post.PostTypeEnum.sell, m.Post.PostTypeEnum.free]), 1), else_=0)).label("supply"),
    ).filter(m.Post.status == m.Post.StatusEnum.available)
    trades = db.query(
        m.Post.category_id.label("category_id"),
        func.count(m.Transaction.id).label("completed_count"),
        func.avg(m.Transaction.agreed_price).label("average_price"),
    ).join(m.Post, m.Post.id == m.Transaction.post_id).filter(m.Transaction.status == m.Transaction.State.completed)
    if campus_id is not None:
        posts = posts.filter(m.Post.campus_id == campus_id)
        trades = trades.filter(m.Post.campus_id == campus_id)
    p = posts.group_by(m.Post.category_id).subquery()
    t = trades.group_by(m.Post.category_id).subquery()
    rows = db.query(
        m.Category.id, m.Category.name,
        func.coalesce(p.c.supply, 0), func.coalesce(p.c.demand, 0),
        func.coalesce(t.c.completed_count, 0), t.c.average_price,
    ).outerjoin(p, p.c.category_id == m.Category.id).outerjoin(t, t.c.category_id == m.Category.id).order_by(m.Category.id).all()
    return [{"category_id": r[0], "category": r[1], "supply": int(r[2]), "demand": int(r[3]),
             "completed_count": int(r[4]), "average_price": float(r[5]) if r[5] is not None else None}
            for r in rows]
