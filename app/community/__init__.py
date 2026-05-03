from flask import Blueprint, render_template, jsonify, request
from flask_login import login_required, current_user
from app import db
from app.models import CommunityPost, PostPhoto, ExchangeRecord, User
from datetime import datetime
import os
from werkzeug.utils import secure_filename
from flask import current_app

community = Blueprint('community', __name__)

@community.route('/')
@login_required
def index():
    return render_template('community.html')

@community.route('/posts', methods=['GET', 'POST'])
@login_required
def posts():
    if request.method == 'GET':
        post_type = request.args.get('type')
        is_active = request.args.get('active', 'true').lower() == 'true'
        
        query = CommunityPost.query.filter_by(is_active=is_active)
        if post_type:
            query = query.filter_by(post_type=post_type)
        
        posts = query.order_by(CommunityPost.created_at.desc()).all()
        result = []
        for post in posts:
            photos = PostPhoto.query.filter_by(post_id=post.id).first()
            result.append({
                'id': post.id,
                'user_id': post.user_id,
                'author_name': post.author.username,
                'title': post.title,
                'content': post.content,
                'post_type': post.post_type,
                'item_type': post.item_type,
                'quantity': post.quantity,
                'location_lat': post.location_lat,
                'location_lng': post.location_lng,
                'is_active': post.is_active,
                'created_at': post.created_at.strftime('%Y-%m-%d %H:%M:%S'),
                'photo': f'/static/uploads/{photos.image_path}' if photos else None
            })
        return jsonify(result)
    
    if request.method == 'POST':
        data = request.form if 'photo' in request.files else request.get_json()
        
        post = CommunityPost(
            user_id=current_user.id,
            title=data.get('title', ''),
            content=data.get('content', ''),
            post_type=data.get('post_type', 'share'),
            item_type=data.get('item_type'),
            quantity=data.get('quantity', type=int) if data.get('quantity') else None,
            location_lat=data.get('location_lat', type=float) if data.get('location_lat') else current_user.location_lat,
            location_lng=data.get('location_lng', type=float) if data.get('location_lng') else current_user.location_lng
        )
        
        db.session.add(post)
        db.session.flush()
        
        if 'photo' in request.files:
            file = request.files['photo']
            if file and file.filename != '' and allowed_file(file.filename, current_app.config):
                filename = secure_filename(f"post_{current_user.id}_{post.id}_{datetime.now().timestamp()}_{file.filename}")
                filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
                file.save(filepath)
                
                post_photo = PostPhoto(post_id=post.id, image_path=filename)
                db.session.add(post_photo)
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': '帖子发布成功',
            'post_id': post.id
        }), 201

@community.route('/posts/<int:post_id>', methods=['GET', 'PUT', 'DELETE'])
@login_required
def post_detail(post_id):
    post = CommunityPost.query.get(post_id)
    if not post:
        return jsonify({'success': False, 'message': '帖子不存在'}), 404
    
    if request.method == 'GET':
        photos = PostPhoto.query.filter_by(post_id=post.id).all()
        photo_urls = [f'/static/uploads/{p.image_path}' for p in photos]
        
        exchanges = ExchangeRecord.query.filter_by(post_id=post.id).all()
        exchange_list = []
        for ex in exchanges:
            exchange_list.append({
                'id': ex.id,
                'requester_id': ex.requester_id,
                'requester_name': User.query.get(ex.requester_id).username,
                'status': ex.status,
                'message': ex.message,
                'created_at': ex.created_at.strftime('%Y-%m-%d %H:%M:%S')
            })
        
        return jsonify({
            'id': post.id,
            'user_id': post.user_id,
            'author_name': post.author.username,
            'title': post.title,
            'content': post.content,
            'post_type': post.post_type,
            'item_type': post.item_type,
            'quantity': post.quantity,
            'location_lat': post.location_lat,
            'location_lng': post.location_lng,
            'is_active': post.is_active,
            'created_at': post.created_at.strftime('%Y-%m-%d %H:%M:%S'),
            'photos': photo_urls,
            'exchanges': exchange_list,
            'is_owner': post.user_id == current_user.id
        })
    
    if request.method == 'PUT':
        if post.user_id != current_user.id:
            return jsonify({'success': False, 'message': '无权限修改此帖子'}), 403
        
        data = request.get_json()
        if data.get('title'):
            post.title = data.get('title')
        if data.get('content'):
            post.content = data.get('content')
        if data.get('item_type'):
            post.item_type = data.get('item_type')
        if data.get('quantity') is not None:
            post.quantity = data.get('quantity')
        if data.get('is_active') is not None:
            post.is_active = data.get('is_active')
        
        db.session.commit()
        return jsonify({'success': True, 'message': '帖子更新成功'})
    
    if request.method == 'DELETE':
        if post.user_id != current_user.id and not current_user.is_admin:
            return jsonify({'success': False, 'message': '无权限删除此帖子'}), 403
        
        photos = PostPhoto.query.filter_by(post_id=post.id).all()
        for photo in photos:
            filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], photo.image_path)
            if os.path.exists(filepath):
                os.remove(filepath)
        
        db.session.delete(post)
        db.session.commit()
        return jsonify({'success': True, 'message': '帖子已删除'})

@community.route('/posts/<int:post_id>/exchange', methods=['POST'])
@login_required
def request_exchange(post_id):
    post = CommunityPost.query.get(post_id)
    if not post:
        return jsonify({'success': False, 'message': '帖子不存在'}), 404
    
    if post.user_id == current_user.id:
        return jsonify({'success': False, 'message': '不能交换自己的物品'}), 400
    
    existing = ExchangeRecord.query.filter_by(
        post_id=post_id,
        requester_id=current_user.id
    ).first()
    if existing:
        return jsonify({'success': False, 'message': '已申请过交换'}), 400
    
    data = request.get_json()
    exchange = ExchangeRecord(
        post_id=post_id,
        requester_id=current_user.id,
        message=data.get('message', '')
    )
    
    db.session.add(exchange)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': '交换请求已发送',
        'exchange_id': exchange.id
    }), 201

@community.route('/exchanges/<int:exchange_id>', methods=['PUT'])
@login_required
def handle_exchange(exchange_id):
    exchange = ExchangeRecord.query.get(exchange_id)
    if not exchange:
        return jsonify({'success': False, 'message': '交换请求不存在'}), 404
    
    if exchange.post.user_id != current_user.id:
        return jsonify({'success': False, 'message': '无权限处理此请求'}), 403
    
    data = request.get_json()
    status = data.get('status')
    
    if status not in ['accepted', 'rejected', 'completed']:
        return jsonify({'success': False, 'message': '无效的状态'}), 400
    
    exchange.status = status
    db.session.commit()
    
    return jsonify({'success': True, 'message': f'交换请求已{status}'})

@community.route('/my-exchanges')
@login_required
def my_exchanges():
    my_posts = CommunityPost.query.filter_by(user_id=current_user.id).all()
    my_post_ids = [p.id for p in my_posts]
    
    incoming = ExchangeRecord.query.filter(
        ExchangeRecord.post_id.in_(my_post_ids)
    ).order_by(ExchangeRecord.created_at.desc()).all()
    
    outgoing = ExchangeRecord.query.filter_by(
        requester_id=current_user.id
    ).order_by(ExchangeRecord.created_at.desc()).all()
    
    def format_exchange(ex):
        return {
            'id': ex.id,
            'post_id': ex.post_id,
            'post_title': ex.post.title,
            'requester_id': ex.requester_id,
            'requester_name': User.query.get(ex.requester_id).username,
            'status': ex.status,
            'message': ex.message,
            'created_at': ex.created_at.strftime('%Y-%m-%d %H:%M:%S')
        }
    
    return jsonify({
        'incoming': [format_exchange(ex) for ex in incoming],
        'outgoing': [format_exchange(ex) for ex in outgoing]
    })

def allowed_file(filename, config):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in config['ALLOWED_EXTENSIONS']
