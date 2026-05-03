from flask import Blueprint, render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_user, logout_user, login_required, current_user
from app import db
from app.models import User
from werkzeug.urls import url_parse
from datetime import datetime

auth = Blueprint('auth', __name__)

@auth.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        
        if not username or not email or not password:
            if request.is_json or request.accept_mimetypes.accept_json:
                return jsonify({'success': False, 'message': '请填写所有必填字段'}), 400
            flash('请填写所有必填字段', 'error')
            return redirect(url_for('auth.register'))
        
        if User.query.filter_by(username=username).first():
            if request.is_json or request.accept_mimetypes.accept_json:
                return jsonify({'success': False, 'message': '用户名已存在'}), 400
            flash('用户名已存在', 'error')
            return redirect(url_for('auth.register'))
        
        if User.query.filter_by(email=email).first():
            if request.is_json or request.accept_mimetypes.accept_json:
                return jsonify({'success': False, 'message': '邮箱已注册'}), 400
            flash('邮箱已注册', 'error')
            return redirect(url_for('auth.register'))
        
        user = User(username=username, email=email)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        
        login_user(user)
        
        if request.is_json or request.accept_mimetypes.accept_json:
            return jsonify({
                'success': True,
                'message': '注册成功',
                'user': {
                    'id': user.id,
                    'username': user.username,
                    'email': user.email
                }
            })
        
        flash('注册成功！', 'success')
        next_page = request.args.get('next')
        if not next_page or url_parse(next_page).netloc != '':
            next_page = url_for('main.dashboard')
        return redirect(next_page)
    
    return render_template('register.html')

@auth.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        remember = request.form.get('remember') == 'on'
        
        user = User.query.filter_by(username=username).first()
        
        if user is None or not user.check_password(password):
            if request.is_json or request.accept_mimetypes.accept_json:
                return jsonify({'success': False, 'message': '用户名或密码错误'}), 401
            flash('用户名或密码错误', 'error')
            return redirect(url_for('auth.login'))
        
        login_user(user, remember=remember)
        
        if request.is_json or request.accept_mimetypes.accept_json:
            return jsonify({
                'success': True,
                'message': '登录成功',
                'user': {
                    'id': user.id,
                    'username': user.username,
                    'email': user.email,
                    'is_admin': user.is_admin
                }
            })
        
        next_page = request.args.get('next')
        if not next_page or url_parse(next_page).netloc != '':
            next_page = url_for('main.dashboard')
        return redirect(next_page)
    
    return render_template('login.html')

@auth.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('main.index'))

@auth.route('/api/profile', methods=['GET', 'PUT'])
@login_required
def profile():
    if request.method == 'GET':
        return jsonify({
            'id': current_user.id,
            'username': current_user.username,
            'email': current_user.email,
            'location_lat': current_user.location_lat,
            'location_lng': current_user.location_lng,
            'is_admin': current_user.is_admin,
            'created_at': current_user.created_at.strftime('%Y-%m-%d')
        })
    
    if request.method == 'PUT':
        data = request.get_json() if request.is_json else request.form
        
        if data.get('email') and data.get('email') != current_user.email:
            if User.query.filter_by(email=data.get('email')).first():
                return jsonify({'success': False, 'message': '邮箱已被使用'}), 400
            current_user.email = data.get('email')
        
        if data.get('location_lat'):
            current_user.location_lat = float(data.get('location_lat'))
        if data.get('location_lng'):
            current_user.location_lng = float(data.get('location_lng'))
        
        if data.get('password'):
            current_user.set_password(data.get('password'))
        
        db.session.commit()
        return jsonify({'success': True, 'message': '个人信息更新成功'})

@auth.route('/api/check')
def check_auth():
    if current_user.is_authenticated:
        return jsonify({
            'is_authenticated': True,
            'user': {
                'id': current_user.id,
                'username': current_user.username,
                'is_admin': current_user.is_admin
            }
        })
    return jsonify({'is_authenticated': False})
