from flask import request
from flask_login import current_user
from flask_socketio import emit, join_room, leave_room
from app import socketio, db
from app.models import User, Alert
from datetime import datetime

connected_users = {}

@socketio.on('connect', namespace='/alerts')
def connect():
    if current_user.is_authenticated:
        user_id = current_user.id
        session_id = request.sid
        
        connected_users[session_id] = user_id
        join_room(f'user_{user_id}')
        
        emit('connected', {
            'user_id': user_id,
            'status': 'connected',
            'timestamp': datetime.utcnow().isoformat()
        })
        
        unread_alerts = Alert.query.filter_by(user_id=user_id, is_read=False).count()
        emit('unread_count', {'count': unread_alerts}, room=f'user_{user_id}')

@socketio.on('disconnect', namespace='/alerts')
def disconnect():
    session_id = request.sid
    if session_id in connected_users:
        user_id = connected_users[session_id]
        leave_room(f'user_{user_id}')
        del connected_users[session_id]

@socketio.on('subscribe', namespace='/alerts')
def subscribe(data):
    if current_user.is_authenticated:
        user_id = current_user.id
        join_room(f'user_{user_id}')
        emit('subscribed', {'user_id': user_id})

@socketio.on('unsubscribe', namespace='/alerts')
def unsubscribe(data):
    if current_user.is_authenticated:
        user_id = current_user.id
        leave_room(f'user_{user_id}')
        emit('unsubscribed', {'user_id': user_id})

@socketio.on('mark_read', namespace='/alerts')
def mark_read(data):
    if current_user.is_authenticated:
        alert_id = data.get('alert_id')
        alert = Alert.query.filter_by(id=alert_id, user_id=current_user.id).first()
        
        if alert:
            alert.is_read = True
            db.session.commit()
            
            unread_alerts = Alert.query.filter_by(user_id=current_user.id, is_read=False).count()
            emit('unread_count', {'count': unread_alerts}, room=f'user_{current_user.id}')
            emit('alert_updated', {'alert_id': alert_id, 'is_read': True}, room=f'user_{current_user.id}')

def send_alert_to_user(user_id, alert_data):
    room = f'user_{user_id}'
    socketio.emit('new_alert', alert_data, room=room, namespace='/alerts')
    
    unread_alerts = Alert.query.filter_by(user_id=user_id, is_read=False).count()
    socketio.emit('unread_count', {'count': unread_alerts}, room=room, namespace='/alerts')

@socketio.on('ping', namespace='/alerts')
def handle_ping():
    emit('pong', {'timestamp': datetime.utcnow().isoformat()})

@socketio.on_error(namespace='/alerts')
def error_handler(e):
    print(f'SocketIO error: {e}')
