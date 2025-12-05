from . import db
from sqlalchemy.sql import func
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, index=True, nullable=False)
    password_hash = db.Column(db.String(128))
    role = db.Column(db.String(20), default='user')  # 'user' or 'admin'
    created_at = db.Column(db.DateTime(timezone=True), server_default=func.now())

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_admin(self):
        return self.role == 'admin'

class SystemSetting(db.Model):
    __tablename__ = 'system_settings'
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(64), unique=True, nullable=False)
    value = db.Column(db.Text)

    @staticmethod
    def get_value(key, default=None):
        setting = SystemSetting.query.filter_by(key=key).first()
        return setting.value if setting else default

class OpinionNews(db.Model):
    __tablename__ = 'opinion_news'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(512), nullable=False)
    source = db.Column(db.String(64))
    url = db.Column(db.Text, nullable=False)
    publish_time = db.Column(db.String(64))
    summary = db.Column(db.Text)
    cover = db.Column(db.Text)
    content = db.Column(db.Text) # 深度采集的内容
    is_deep_crawled = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime(timezone=True), server_default=func.now())

class CrawlRule(db.Model):
    __tablename__ = 'crawl_rules'
    id = db.Column(db.Integer, primary_key=True)
    site_name = db.Column(db.String(128), nullable=False, unique=True)
    domain = db.Column(db.String(128))
    title_xpath = db.Column(db.String(512))
    content_xpath = db.Column(db.String(512))
    headers = db.Column(db.Text) # JSON string
    created_at = db.Column(db.DateTime(timezone=True), server_default=func.now())
    updated_at = db.Column(db.DateTime(timezone=True), onupdate=func.now(), server_default=func.now())

class SourceBinding(db.Model):
    """
    Mapping between Source Name and Crawl Rule.
    One Source can have multiple Rules (tried in order).
    """
    __tablename__ = 'source_bindings'
    id = db.Column(db.Integer, primary_key=True)
    source_name = db.Column(db.String(64), index=True, nullable=False)
    rule_id = db.Column(db.Integer, db.ForeignKey('crawl_rules.id'), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), server_default=func.now())
    
    rule = db.relationship('CrawlRule', backref='bindings')

class Sample(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(128), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), server_default=func.now())

class NewsDetail(db.Model):
    __tablename__ = 'news_details'
    id = db.Column(db.Integer, primary_key=True)
    news_id = db.Column(db.Integer, db.ForeignKey('opinion_news.id'), unique=True, nullable=False)
    title = db.Column(db.String(512))
    content = db.Column(db.Text)
    created_at = db.Column(db.DateTime(timezone=True), server_default=func.now())
    
    news = db.relationship('OpinionNews', backref=db.backref('detail', uselist=False))

class AiModel(db.Model):
    __tablename__ = 'ai_models'
    id = db.Column(db.Integer, primary_key=True)
    provider = db.Column(db.String(64), nullable=False) # e.g., OpenAI
    api_base = db.Column(db.String(256)) # API URL
    api_key = db.Column(db.String(256)) # API Key
    model_name = db.Column(db.String(128), nullable=False) # Model Name
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime(timezone=True), server_default=func.now())
    updated_at = db.Column(db.DateTime(timezone=True), onupdate=func.now(), server_default=func.now())
