from flask import Blueprint, render_template
from flask_login import login_required
from app.models import OpinionNews
from sqlalchemy import func
from app import db

bp = Blueprint("main", __name__)

@bp.route("/")
@login_required
def index():
    # 统计数据
    total_count = OpinionNews.query.count()
    deep_crawled_count = OpinionNews.query.filter_by(is_deep_crawled=True).count()
    
    # 最新5条数据
    latest_news = OpinionNews.query.order_by(OpinionNews.created_at.desc()).limit(5).all()
    
    # 来源分布 (Top 5)
    source_stats = db.session.query(OpinionNews.source, func.count(OpinionNews.id)).group_by(OpinionNews.source).order_by(func.count(OpinionNews.id).desc()).limit(5).all()
    source_labels = [s[0] or '未知' for s in source_stats]
    source_data = [s[1] for s in source_stats]
    
    return render_template("index.html", 
                           total_count=total_count, 
                           deep_crawled_count=deep_crawled_count, 
                           latest_news=latest_news,
                           source_labels=source_labels,
                           source_data=source_data)
