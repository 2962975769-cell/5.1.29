from flask import Blueprint, render_template, jsonify, request
from flask_login import login_required, current_user
from app.models import Plant, PlantVariety, SensorData, GrowthNote, Alert
from datetime import datetime, timedelta
import random

main = Blueprint('main', __name__)

@main.route('/')
def index():
    return render_template('index.html')

@main.route('/dashboard')
@login_required
def dashboard():
    return render_template('dashboard.html')

@main.route('/api/dashboard/stats')
@login_required
def dashboard_stats():
    plants = Plant.query.filter_by(user_id=current_user.id).all()
    total_plants = len(plants)
    healthy_plants = sum(1 for p in plants if p.health_status == 'healthy')
    alerts = Alert.query.filter_by(user_id=current_user.id, is_read=False).count()
    
    return jsonify({
        'total_plants': total_plants,
        'healthy_plants': healthy_plants,
        'unread_alerts': alerts,
        'today': datetime.now().strftime('%Y-%m-%d')
    })

@main.route('/api/dashboard/recent-plants')
@login_required
def recent_plants():
    plants = Plant.query.filter_by(user_id=current_user.id).order_by(Plant.created_at.desc()).limit(5).all()
    result = []
    for p in plants:
        result.append({
            'id': p.id,
            'name': p.custom_name or p.variety.name,
            'variety': p.variety.name,
            'progress': p.get_growth_progress(),
            'health_status': p.health_status,
            'plant_date': p.plant_date.strftime('%Y-%m-%d') if p.plant_date else None
        })
    return jsonify(result)

@main.route('/test-api')
@login_required
def test_api():
    return render_template('test_api.html')
