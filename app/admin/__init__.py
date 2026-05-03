from flask import Blueprint, render_template, jsonify
from flask_login import login_required, current_user
from app import db
from app.models import User, Plant, SensorData, HealthRecord, CommunityPost
from datetime import datetime, timedelta
from sqlalchemy import func, and_

admin = Blueprint('admin', __name__)

@admin.before_request
def check_admin():
    if not current_user.is_authenticated or not current_user.is_admin:
        return jsonify({'success': False, 'message': '需要管理员权限'}), 403

@admin.route('/')
@login_required
def index():
    return render_template('admin/index.html')

@admin.route('/stats')
@login_required
def stats():
    total_users = User.query.count()
    total_plants = Plant.query.count()
    total_posts = CommunityPost.query.count()
    
    today = datetime.utcnow().date()
    new_users_today = User.query.filter(
        func.date(User.created_at) == today
    ).count()
    
    health_status_stats = db.session.query(
        Plant.health_status,
        func.count(Plant.id).label('count')
    ).group_by(Plant.health_status).all()
    
    health_data = {}
    for status, count in health_status_stats:
        health_data[status] = count
    
    return jsonify({
        'total_users': total_users,
        'total_plants': total_plants,
        'total_posts': total_posts,
        'new_users_today': new_users_today,
        'health_status': health_data
    })

@admin.route('/users')
@login_required
def users():
    users = User.query.order_by(User.created_at.desc()).all()
    result = []
    for u in users:
        plant_count = Plant.query.filter_by(user_id=u.id).count()
        result.append({
            'id': u.id,
            'username': u.username,
            'email': u.email,
            'location_lat': u.location_lat,
            'location_lng': u.location_lng,
            'is_admin': u.is_admin,
            'plant_count': plant_count,
            'created_at': u.created_at.strftime('%Y-%m-%d')
        })
    return jsonify(result)

@admin.route('/plants')
@login_required
def plants():
    plants = Plant.query.order_by(Plant.created_at.desc()).all()
    result = []
    for p in plants:
        result.append({
            'id': p.id,
            'user_id': p.user_id,
            'username': p.owner.username,
            'variety_id': p.variety_id,
            'variety_name': p.variety.name,
            'custom_name': p.custom_name,
            'health_status': p.health_status,
            'growth_progress': p.get_growth_progress(),
            'location_lat': p.location_lat,
            'location_lng': p.location_lng,
            'plant_date': p.plant_date.strftime('%Y-%m-%d') if p.plant_date else None,
            'created_at': p.created_at.strftime('%Y-%m-%d')
        })
    return jsonify(result)

@admin.route('/heatmap-data')
@login_required
def heatmap_data():
    all_plants = Plant.query.all()
    result = []
    
    for plant in all_plants:
        lat = plant.location_lat or plant.owner.location_lat
        lng = plant.location_lng or plant.owner.location_lng
        
        if lat and lng:
            health_score = 100
            if plant.health_status == 'stressed':
                health_score = 60
            elif plant.health_status == 'sick':
                health_score = 30
            
            result.append({
                'lat': lat,
                'lng': lng,
                'count': 1,
                'health_score': health_score,
                'variety': plant.variety.name
            })
    
    return jsonify(result)

@admin.route('/plant-stats')
@login_required
def plant_stats():
    since_date = datetime.utcnow() - timedelta(days=30)
    
    stats = db.session.query(
        func.date(SensorData.timestamp).label('date'),
        func.avg(SensorData.soil_moisture).label('avg_moisture'),
        func.avg(SensorData.soil_temperature).label('avg_temp'),
        func.avg(SensorData.ambient_humidity).label('avg_humidity'),
        func.avg(SensorData.sunlight_intensity).label('avg_sunlight')
    ).filter(
        SensorData.timestamp >= since_date
    ).group_by(
        func.date(SensorData.timestamp)
    ).order_by(
        func.date(SensorData.timestamp)
    ).all()
    
    result = []
    for row in stats:
        result.append({
            'date': str(row.date),
            'avg_moisture': round(row.avg_moisture, 1) if row.avg_moisture else None,
            'avg_temp': round(row.avg_temp, 1) if row.avg_temp else None,
            'avg_humidity': round(row.avg_humidity, 1) if row.avg_humidity else None,
            'avg_sunlight': round(row.avg_sunlight, 1) if row.avg_sunlight else None
        })
    
    return jsonify(result)

@admin.route('/variety-stats')
@login_required
def variety_stats():
    stats = db.session.query(
        PlantVariety.name,
        func.count(Plant.id).label('count'),
        func.avg(func.julianday(datetime.utcnow()) - func.julianday(Plant.plant_date)).label('avg_growth_days')
    ).join(Plant).group_by(PlantVariety.name).all()
    
    result = []
    for row in stats:
        result.append({
            'variety': row.name,
            'count': row.count,
            'avg_growth_days': round(row.avg_growth_days, 1) if row.avg_growth_days else 0
        })
    
    return jsonify(result)
