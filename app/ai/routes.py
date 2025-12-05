from flask import render_template, request, jsonify
from flask_login import login_required
import requests
from app import db
from app.models import AiModel
from . import bp

@bp.route('/manage')
@login_required
def manage():
    return render_template('ai/engine_manage.html')

@bp.route('/api/list', methods=['GET'])
@login_required
def list_models():
    page = request.args.get('page', 1, type=int)
    limit = request.args.get('limit', 10, type=int)
    
    query = AiModel.query.order_by(AiModel.created_at.desc())
    pagination = query.paginate(page=page, per_page=limit, error_out=False)
    
    models = []
    for m in pagination.items:
        models.append({
            'id': m.id,
            'provider': m.provider,
            'api_base': m.api_base,
            'api_key': m.api_key[:8] + '***' if m.api_key else '', # Mask API Key
            'model_name': m.model_name,
            'created_at': m.created_at.strftime('%Y-%m-%d %H:%M:%S') if m.created_at else ''
        })
        
    return jsonify({
        'code': 0,
        'msg': '',
        'count': pagination.total,
        'data': models
    })

@bp.route('/api/add', methods=['POST'])
@login_required
def add_model():
    data = request.json
    provider = data.get('provider')
    api_base = data.get('api_base')
    api_key = data.get('api_key')
    model_name = data.get('model_name')
    
    if not provider or not model_name:
        return jsonify({'code': 400, 'msg': '服务商名称和模型名称必填'})
        
    model = AiModel(
        provider=provider,
        api_base=api_base,
        api_key=api_key,
        model_name=model_name
    )
    db.session.add(model)
    db.session.commit()
    return jsonify({'code': 200, 'msg': '添加成功'})

@bp.route('/api/update', methods=['POST'])
@login_required
def update_model():
    data = request.json
    id = data.get('id')
    model = AiModel.query.get(id)
    if not model:
        return jsonify({'code': 404, 'msg': '模型不存在'})
        
    model.provider = data.get('provider', model.provider)
    model.api_base = data.get('api_base', model.api_base)
    if data.get('api_key'): # Only update if provided
        model.api_key = data.get('api_key')
    model.model_name = data.get('model_name', model.model_name)
    
    db.session.commit()
    return jsonify({'code': 200, 'msg': '更新成功'})

@bp.route('/api/delete', methods=['POST'])
@login_required
def delete_model():
    data = request.json
    id = data.get('id')
    model = AiModel.query.get(id)
    if not model:
        return jsonify({'code': 404, 'msg': '模型不存在'})
        
    db.session.delete(model)
    db.session.commit()
    return jsonify({'code': 200, 'msg': '删除成功'})

@bp.route('/api/chat', methods=['POST'])
@login_required
def chat():
    data = request.json
    id = data.get('id')
    message = data.get('message')
    
    if not id or not message:
        return jsonify({'code': 400, 'msg': 'Parameters missing'})
        
    model = AiModel.query.get(id)
    if not model:
        return jsonify({'code': 404, 'msg': 'Model not found'})
        
    if not model.api_key:
        return jsonify({'code': 400, 'msg': 'API Key not set for this model'})

    # Default headers and payload for OpenAI compatible API
    headers = {
        "Authorization": f"Bearer {model.api_key}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "model": model.model_name,
        "messages": [{"role": "user", "content": message}],
        "temperature": 0.7
    }
    
    api_url = model.api_base
    if not api_url:
        # Default to OpenAI official API if not set
        api_url = "https://api.openai.com/v1/chat/completions"
    else:
        # Normalize API URL
        api_url = api_url.rstrip('/')
        if not api_url.endswith('/chat/completions'):
             # Check if it ends with v1 or similar version, if not, maybe append it? 
             # Let's assume standard OpenAI compatible usually needs /chat/completions appended
             api_url = f"{api_url}/chat/completions"
            
    try:
        # print(f"Requesting {api_url} with model {model.model_name}")
        response = requests.post(api_url, headers=headers, json=payload, timeout=60)
        
        if response.status_code == 200:
            res_data = response.json()
            # OpenAI format: choices[0].message.content
            if 'choices' in res_data and len(res_data['choices']) > 0:
                reply = res_data['choices'][0]['message']['content']
                return jsonify({'code': 200, 'msg': 'Success', 'data': {'reply': reply}})
            else:
                 return jsonify({'code': 500, 'msg': f'Unexpected response format: {res_data}'})
        else:
            return jsonify({'code': 500, 'msg': f'API Error: {response.status_code} - {response.text}'})
            
    except Exception as e:
        return jsonify({'code': 500, 'msg': f'Request failed: {str(e)}'})
