from flask import render_template, request, jsonify, Response, stream_with_context, make_response
from flask_login import login_required
from app.crawl import bp
from app.spider.baidu import crawl_baidu_news, crawl_news_content
from app.spider.sogou import crawl_sogou_news
from app.spider.extractor import smart_crawl
from app import db
from app.models import OpinionNews, CrawlRule, NewsDetail, SourceBinding
import json
from datetime import datetime
import csv
import io

@bp.route('/api/search', methods=['POST'])
@login_required
def search_news():
    data = request.get_json()
    keyword = data.get('keyword')
    limit = data.get('limit', 50) # 默认50条
    source = data.get('source', 'baidu')
    
    try:
        limit = int(limit)
    except:
        limit = 50

    if not keyword:
        return jsonify({'code': 400, 'msg': '请输入关键词', 'data': []})
    
    def generate():
        try:
            if source == 'baidu':
                # 调用生成器
                for event in crawl_baidu_news(keyword, max_count=limit):
                    yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
            elif source == 'sogou':
                 for event in crawl_sogou_news(keyword, max_count=limit):
                    yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
            else:
                 yield f"data: {json.dumps({'type': 'error', 'message': f'暂不支持 {source} 来源'}, ensure_ascii=False)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)}, ensure_ascii=False)}\n\n"

    return Response(stream_with_context(generate()), mimetype='text/event-stream')

@bp.route('/api/deep_crawl', methods=['POST'])
@login_required
def deep_crawl():
    data = request.get_json()
    news_id = data.get('id')
    url = data.get('url')
    
    if not news_id and not url:
        return jsonify({'code': 400, 'msg': 'ID or URL is required'})
        
    news = None
    if news_id:
        news = OpinionNews.query.get(news_id)
        if news:
            url = news.url
    
    if not url:
         return jsonify({'code': 400, 'msg': 'URL not found'})

    # 1. Determine rules to try
    rules_to_try = []
    
    # A. Check explicit Source Bindings
    if news and news.source:
        bindings = SourceBinding.query.filter_by(source_name=news.source).all()
        for b in bindings:
            if b.rule:
                rules_to_try.append(b.rule)
                
    # B. Check Legacy Name Match (Fallback)
    if news and news.source:
        legacy_rule = CrawlRule.query.filter_by(site_name=news.source).first()
        if legacy_rule and legacy_rule not in rules_to_try:
            rules_to_try.append(legacy_rule)

    # C. Add None for generic fallback
    rules_to_try.append(None)
    
    # 2. Execute Strategy
    final_result = {'success': False, 'error': 'No strategy worked'}
    
    for rule in rules_to_try:
        # Try this rule
        print(f"Trying rule: {rule.site_name if rule else 'Generic'}")
        result = smart_crawl(url, rule)
        if result['success']:
            final_result = result
            break
    
    if final_result['success']:
        return jsonify({
            'code': 200, 
            'msg': 'Success', 
            'data': {
                'content': final_result.get('content'),
                'title': final_result.get('title'), 
                'method': final_result.get('method')
            }
        })
    else:
        return jsonify({'code': 500, 'msg': final_result.get('error', 'Crawl failed')})

@bp.route('/api/save', methods=['POST'])
@login_required
def save_news():
    data_list = request.get_json()
    
    if not isinstance(data_list, list):
        data_list = [data_list] # Allow single item too
        
    saved_count = 0
    for item in data_list:
        # Check if already exists
        exists = OpinionNews.query.filter_by(url=item.get('url')).first()
        if not exists:
            created_at_val = None
            if item.get('crawl_time'):
                try:
                    created_at_val = datetime.strptime(item.get('crawl_time'), '%Y-%m-%d %H:%M:%S')
                except:
                    pass
                    
            news_kwargs = {
                'title': item.get('title'),
                'source': item.get('source'),
                'url': item.get('url'),
                'publish_time': item.get('publish_time', ''),
                'summary': item.get('summary'),
                'cover': item.get('cover'),
                'content': item.get('content', ''),
                'is_deep_crawled': item.get('is_deep_crawled', False)
            }
            if created_at_val:
                news_kwargs['created_at'] = created_at_val
                
            news = OpinionNews(**news_kwargs)
            db.session.add(news)
            saved_count += 1
            
    try:
        db.session.commit()
        return jsonify({'code': 200, 'msg': f'成功保存 {saved_count} 条数据'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'code': 500, 'msg': f'保存失败: {str(e)}'})

@bp.route('/index')
@login_required
def index():
    return render_template('crawl/index.html')

@bp.route('/manage')
@login_required
def manage():
    return render_template('crawl/data_manage.html')

@bp.route('/api/news/list', methods=['GET'])
@login_required
def news_list():
    page = request.args.get('page', 1, type=int)
    limit = request.args.get('limit', 10, type=int)
    keyword = request.args.get('keyword', '')
    sort_field = request.args.get('sort', 'created_at')
    sort_order = request.args.get('order', 'desc')
    
    query = OpinionNews.query
    
    if keyword:
        query = query.filter(OpinionNews.title.contains(keyword) | OpinionNews.source.contains(keyword))
        
    # Sorting
    if sort_field == 'id':
        sort_column = OpinionNews.id
    else:
        sort_column = OpinionNews.created_at
        
    if sort_order == 'asc':
        query = query.order_by(sort_column.asc())
    else:
        query = query.order_by(sort_column.desc())
        
    # Secondary sort by ID desc to ensure stable pagination
    if sort_field != 'id':
        query = query.order_by(OpinionNews.id.desc())

    pagination = query.paginate(page=page, per_page=limit, error_out=False)
    
    data = []
    for item in pagination.items:
        # 根据需求：从新表中读取数据，如果没有数据则状态为未采集
        detail = NewsDetail.query.filter_by(news_id=item.id).first()
        content = detail.content if detail else ''
        is_deep_crawled = True if detail else False

        data.append({
            'id': item.id,
            'title': item.title,
            'source': item.source,
            'publish_time': item.publish_time,
            'is_deep_crawled': is_deep_crawled,
            'created_at': item.created_at.strftime('%Y-%m-%d %H:%M:%S') if item.created_at else '',
            'url': item.url,
            'content': content,
            'cover': item.cover,
            'summary': item.summary
        })
        
    return jsonify({
        'code': 0,
        'msg': '',
        'count': pagination.total,
        'data': data
    })

@bp.route('/api/news/deep_crawl_batch', methods=['POST'])
@login_required
def deep_crawl_batch():
    data = request.get_json()
    ids = data.get('ids', [])
    
    if not ids:
        return jsonify({'code': 400, 'msg': 'No IDs provided'})
        
    success_count = 0
    fail_count = 0
    
    news_list = OpinionNews.query.filter(OpinionNews.id.in_(ids)).all()
    
    for news in news_list:
        try:
            # Determine rules (Shared Logic with deep_crawl)
            rules_to_try = []
            
            # A. Check explicit Source Bindings
            if news.source:
                bindings = SourceBinding.query.filter_by(source_name=news.source).all()
                for b in bindings:
                    if b.rule:
                        rules_to_try.append(b.rule)
                        
            # B. Check Legacy Name Match
            if news.source:
                legacy_rule = CrawlRule.query.filter_by(site_name=news.source).first()
                if legacy_rule and legacy_rule not in rules_to_try:
                    rules_to_try.append(legacy_rule)
            
            # C. Generic
            rules_to_try.append(None)
            
            # Execute
            result = {'success': False}
            for rule in rules_to_try:
                result = smart_crawl(news.url, rule)
                if result['success']:
                    break
            
            if result['success']:
                # 保存到 NewsDetail 表
                detail = NewsDetail.query.filter_by(news_id=news.id).first()
                if not detail:
                    detail = NewsDetail(news_id=news.id)
                
                # 优先使用采集到的标题，否则使用原标题
                detail.title = result.get('title') if result.get('title') else news.title
                detail.content = result['content']
                db.session.add(detail)

                news.is_deep_crawled = True
                success_count += 1
            else:
                fail_count += 1
                
        except Exception as e:
            print(f"Deep crawl error for {news.id}: {e}")
            fail_count += 1
            
    try:
        db.session.commit()
        return jsonify({'code': 200, 'msg': f'采集完成: 成功 {success_count}, 失败 {fail_count}'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'code': 500, 'msg': f'Database error: {str(e)}'})

@bp.route('/api/news/delete', methods=['POST'])
@login_required
def news_delete():
    data = request.get_json()
    ids = data.get('ids', [])
    
    if not ids:
        return jsonify({'code': 400, 'msg': 'No IDs provided'})
        
    try:
        OpinionNews.query.filter(OpinionNews.id.in_(ids)).delete(synchronize_session=False)
        db.session.commit()
        return jsonify({'code': 200, 'msg': '删除成功'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'code': 500, 'msg': f'删除失败: {str(e)}'})

@bp.route('/api/news/update', methods=['POST'])
@login_required
def news_update():
    data = request.get_json()
    id = data.get('id')
    
    if not id:
        return jsonify({'code': 400, 'msg': 'ID is required'})
        
    news = OpinionNews.query.get(id)
    if not news:
        return jsonify({'code': 404, 'msg': 'News not found'})
        
    if 'content' in data:
        # news.content = data['content']
        # 保存到 NewsDetail
        detail = NewsDetail.query.filter_by(news_id=id).first()
        if not detail:
            detail = NewsDetail(news_id=id)
            detail.title = news.title
        detail.content = data['content']
        db.session.add(detail)

    if 'is_deep_crawled' in data:
        news.is_deep_crawled = data['is_deep_crawled']
        
    try:
        db.session.commit()
        return jsonify({'code': 200, 'msg': 'Update success'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'code': 500, 'msg': f'Update failed: {str(e)}'})

@bp.route('/api/news/export', methods=['GET'])
@login_required
def news_export():
    keyword = request.args.get('keyword', '')
    
    query = OpinionNews.query
    if keyword:
        query = query.filter(OpinionNews.title.contains(keyword) | OpinionNews.source.contains(keyword))
        
    news_list = query.order_by(OpinionNews.created_at.desc()).all()
    
    # Create CSV
    si = io.StringIO()
    cw = csv.writer(si)
    
    # Write header
    cw.writerow(['ID', '标题', '来源', '发布时间', 'URL', '摘要', '创建时间'])
    
    for news in news_list:
        cw.writerow([
            news.id,
            news.title,
            news.source,
            news.publish_time,
            news.url,
            news.summary,
            news.created_at
        ])
        
    output = make_response(si.getvalue())
    output.headers["Content-Disposition"] = "attachment; filename=news_export.csv"
    output.headers["Content-type"] = "text/csv"
    return output

@bp.route('/rules')
@login_required
def rules():
    return render_template('crawl/rules.html')

@bp.route('/api/rules/list', methods=['GET'])
@login_required
def rules_list():
    page = request.args.get('page', 1, type=int)
    limit = request.args.get('limit', 10, type=int)
    
    pagination = CrawlRule.query.order_by(CrawlRule.created_at.desc()).paginate(page=page, per_page=limit, error_out=False)
    
    data = []
    for item in pagination.items:
        data.append({
            'id': item.id,
            'site_name': item.site_name,
            'domain': item.domain,
            'title_xpath': item.title_xpath,
            'content_xpath': item.content_xpath,
            'headers': item.headers,
            'created_at': item.created_at.strftime('%Y-%m-%d %H:%M:%S') if item.created_at else '',
            'updated_at': item.updated_at.strftime('%Y-%m-%d %H:%M:%S') if item.updated_at else ''
        })
        
    return jsonify({
        'code': 0,
        'msg': '',
        'count': pagination.total,
        'data': data
    })

@bp.route('/api/rules/all', methods=['GET'])
@login_required
def rules_all():
    """Return all rules for selection dropdown"""
    rules = CrawlRule.query.order_by(CrawlRule.site_name.asc()).all()
    data = []
    for item in rules:
        data.append({
            'id': item.id,
            'site_name': item.site_name,
            'domain': item.domain
        })
    return jsonify({'code': 0, 'msg': '', 'data': data})

@bp.route('/api/rules/add', methods=['POST'])
@login_required
def rules_add():
    data = request.get_json()
    site_name = data.get('site_name')
    domain = data.get('domain')
    
    if not site_name:
        return jsonify({'code': 400, 'msg': 'Site Name is required'})
        
    if CrawlRule.query.filter_by(site_name=site_name).first():
        return jsonify({'code': 400, 'msg': 'Site Name already exists'})

    rule = CrawlRule(
        site_name=site_name,
        domain=domain,
        title_xpath=data.get('title_xpath'),
        content_xpath=data.get('content_xpath'),
        headers=data.get('headers')
    )
    
    try:
        db.session.add(rule)
        db.session.commit()
        return jsonify({'code': 200, 'msg': 'Add success'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'code': 500, 'msg': str(e)})

@bp.route('/api/rules/update', methods=['POST'])
@login_required
def rules_update():
    data = request.get_json()
    id = data.get('id')
    
    rule = CrawlRule.query.get(id)
    if not rule:
        return jsonify({'code': 404, 'msg': 'Rule not found'})
        
    if 'site_name' in data:
        existing = CrawlRule.query.filter_by(site_name=data['site_name']).first()
        if existing and existing.id != id:
             return jsonify({'code': 400, 'msg': 'Site Name already exists'})
        rule.site_name = data['site_name']
        
    if 'domain' in data: rule.domain = data['domain']
    if 'title_xpath' in data: rule.title_xpath = data['title_xpath']
    if 'content_xpath' in data: rule.content_xpath = data['content_xpath']
    if 'headers' in data: rule.headers = data['headers']
    
    try:
        db.session.commit()
        return jsonify({'code': 200, 'msg': 'Update success'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'code': 500, 'msg': str(e)})

@bp.route('/api/rules/delete', methods=['POST'])
@login_required
def rules_delete():
    data = request.get_json()
    ids = data.get('ids', [])
    
    if not ids:
         return jsonify({'code': 400, 'msg': 'No IDs provided'})

    try:
        CrawlRule.query.filter(CrawlRule.id.in_(ids)).delete(synchronize_session=False)
        db.session.commit()
        return jsonify({'code': 200, 'msg': 'Delete success'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'code': 500, 'msg': str(e)})

# --- Source Binding APIs ---

@bp.route('/api/bindings/list', methods=['GET'])
@login_required
def bindings_list():
    source_name = request.args.get('source_name')
    if not source_name:
        return jsonify({'code': 400, 'msg': 'Source Name is required'})
        
    bindings = SourceBinding.query.filter_by(source_name=source_name).all()
    
    data = []
    for b in bindings:
        data.append({
            'id': b.id,
            'rule_id': b.rule_id,
            'rule_name': b.rule.site_name if b.rule else 'Unknown',
            'created_at': b.created_at.strftime('%Y-%m-%d %H:%M:%S')
        })
        
    return jsonify({'code': 0, 'msg': '', 'data': data})

@bp.route('/api/bindings/add', methods=['POST'])
@login_required
def bindings_add():
    data = request.get_json()
    source_name = data.get('source_name')
    rule_id = data.get('rule_id')
    
    if not source_name or not rule_id:
        return jsonify({'code': 400, 'msg': 'Source Name and Rule ID required'})
        
    # Check if already bound
    exists = SourceBinding.query.filter_by(source_name=source_name, rule_id=rule_id).first()
    if exists:
        return jsonify({'code': 400, 'msg': 'Already bound'})
        
    binding = SourceBinding(source_name=source_name, rule_id=rule_id)
    
    try:
        db.session.add(binding)
        db.session.commit()
        return jsonify({'code': 200, 'msg': 'Binding added'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'code': 500, 'msg': str(e)})

@bp.route('/api/bindings/delete', methods=['POST'])
@login_required
def bindings_delete():
    data = request.get_json()
    id = data.get('id')
    
    if not id:
        return jsonify({'code': 400, 'msg': 'ID required'})
        
    try:
        SourceBinding.query.filter_by(id=id).delete()
        db.session.commit()
        return jsonify({'code': 200, 'msg': 'Binding removed'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'code': 500, 'msg': str(e)})
