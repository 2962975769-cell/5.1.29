from flask import Blueprint, jsonify, request
from flask_login import login_required, current_user
from app import db
from app.models import (
    Plant, PlantVariety, SensorData, GrowthNote, 
    PlantPhoto, HealthRecord, Alert, User
)
from app.services.weather_service import weather_service, sensor_simulator
from app.services.growth_model import recommendation_engine, growth_model
from datetime import datetime, timedelta
import random
import os
from werkzeug.utils import secure_filename
from flask import current_app

api = Blueprint('api', __name__)

@api.route('/varieties')
def get_varieties():
    varieties = PlantVariety.query.all()
    result = []
    for v in varieties:
        result.append({
            'id': v.id,
            'name': v.name,
            'scientific_name': v.scientific_name,
            'optimal_temp_min': v.optimal_temp_min,
            'optimal_temp_max': v.optimal_temp_max,
            'optimal_humidity_min': v.optimal_humidity_min,
            'optimal_humidity_max': v.optimal_humidity_max,
            'watering_frequency_days': v.watering_frequency_days,
            'sunlight_hours': v.sunlight_hours,
            'growth_days': v.growth_days,
            'description': v.description,
            'image_url': v.image_url
        })
    return jsonify(result)

@api.route('/plants', methods=['GET', 'POST'])
@login_required
def plants():
    if request.method == 'GET':
        plants = Plant.query.filter_by(user_id=current_user.id).all()
        result = []
        for p in plants:
            result.append({
                'id': p.id,
                'custom_name': p.custom_name,
                'variety_id': p.variety_id,
                'variety_name': p.variety.name,
                'location_lat': p.location_lat,
                'location_lng': p.location_lng,
                'plant_date': p.plant_date.strftime('%Y-%m-%d') if p.plant_date else None,
                'health_status': p.health_status,
                'last_watered': p.last_watered.strftime('%Y-%m-%d %H:%M') if p.last_watered else None,
                'last_fertilized': p.last_fertilized.strftime('%Y-%m-%d %H:%M') if p.last_fertilized else None,
                'current_growth_stage': p.current_growth_stage,
                'growth_progress': p.get_growth_progress(),
                'created_at': p.created_at.strftime('%Y-%m-%d')
            })
        return jsonify(result)
    
    if request.method == 'POST':
        data = request.get_json()
        variety_id = data.get('variety_id')
        variety = PlantVariety.query.get(variety_id)
        
        if not variety:
            return jsonify({'success': False, 'message': '品种不存在'}), 400
        
        plant = Plant(
            user_id=current_user.id,
            variety_id=variety_id,
            custom_name=data.get('custom_name'),
            location_lat=data.get('location_lat'),
            location_lng=data.get('location_lng')
        )
        
        plant_date = data.get('plant_date')
        if plant_date:
            plant.plant_date = datetime.strptime(plant_date, '%Y-%m-%d')
        
        db.session.add(plant)
        db.session.commit()
        
        generate_initial_sensor_data(plant.id)
        
        return jsonify({
            'success': True,
            'message': '植物添加成功',
            'plant_id': plant.id
        }), 201

@api.route('/plants/<int:plant_id>', methods=['GET', 'PUT', 'DELETE'])
@login_required
def plant_detail(plant_id):
    plant = Plant.query.filter_by(id=plant_id, user_id=current_user.id).first()
    
    if not plant:
        return jsonify({'success': False, 'message': '植物不存在'}), 404
    
    if request.method == 'GET':
        return jsonify({
            'id': plant.id,
            'custom_name': plant.custom_name,
            'variety_id': plant.variety_id,
            'variety_name': plant.variety.name,
            'location_lat': plant.location_lat,
            'location_lng': plant.location_lng,
            'plant_date': plant.plant_date.strftime('%Y-%m-%d') if plant.plant_date else None,
            'health_status': plant.health_status,
            'last_watered': plant.last_watered.strftime('%Y-%m-%d %H:%M') if plant.last_watered else None,
            'last_fertilized': plant.last_fertilized.strftime('%Y-%m-%d %H:%M') if plant.last_fertilized else None,
            'current_growth_stage': plant.current_growth_stage,
            'growth_progress': plant.get_growth_progress()
        })
    
    if request.method == 'PUT':
        data = request.get_json()
        if data.get('custom_name'):
            plant.custom_name = data.get('custom_name')
        if data.get('location_lat') is not None:
            plant.location_lat = data.get('location_lat')
        if data.get('location_lng') is not None:
            plant.location_lng = data.get('location_lng')
        if data.get('health_status'):
            plant.health_status = data.get('health_status')
        if data.get('current_growth_stage'):
            plant.current_growth_stage = data.get('current_growth_stage')
        if data.get('plant_date'):
            plant.plant_date = datetime.strptime(data.get('plant_date'), '%Y-%m-%d')
        
        db.session.commit()
        return jsonify({'success': True, 'message': '植物信息更新成功'})
    
    if request.method == 'DELETE':
        db.session.delete(plant)
        db.session.commit()
        return jsonify({'success': True, 'message': '植物已删除'})

@api.route('/plants/<int:plant_id>/water', methods=['POST'])
@login_required
def water_plant(plant_id):
    plant = Plant.query.filter_by(id=plant_id, user_id=current_user.id).first()
    if not plant:
        return jsonify({'success': False, 'message': '植物不存在'}), 404
    
    plant.last_watered = datetime.utcnow()
    db.session.commit()
    
    return jsonify({'success': True, 'message': '浇水记录已更新'})

@api.route('/plants/<int:plant_id>/fertilize', methods=['POST'])
@login_required
def fertilize_plant(plant_id):
    plant = Plant.query.filter_by(id=plant_id, user_id=current_user.id).first()
    if not plant:
        return jsonify({'success': False, 'message': '植物不存在'}), 404
    
    plant.last_fertilized = datetime.utcnow()
    db.session.commit()
    
    return jsonify({'success': True, 'message': '施肥记录已更新'})

@api.route('/plants/<int:plant_id>/sensor-data')
@login_required
def plant_sensor_data(plant_id):
    plant = Plant.query.filter_by(id=plant_id, user_id=current_user.id).first()
    if not plant:
        return jsonify({'success': False, 'message': '植物不存在'}), 404
    
    hours = request.args.get('hours', 24, type=int)
    since = datetime.utcnow() - timedelta(hours=hours)
    
    sensor_data = SensorData.query.filter_by(plant_id=plant_id).filter(
        SensorData.timestamp >= since
    ).order_by(SensorData.timestamp).all()
    
    result = []
    for data in sensor_data:
        result.append({
            'timestamp': data.timestamp.strftime('%Y-%m-%d %H:%M:%S'),
            'soil_moisture': data.soil_moisture,
            'soil_temperature': data.soil_temperature,
            'soil_ph': data.soil_ph,
            'soil_nutrient_n': data.soil_nutrient_n,
            'soil_nutrient_p': data.soil_nutrient_p,
            'soil_nutrient_k': data.soil_nutrient_k,
            'ambient_humidity': data.ambient_humidity,
            'ambient_temperature': data.ambient_temperature,
            'sunlight_intensity': data.sunlight_intensity
        })
    
    return jsonify(result)

@api.route('/plants/<int:plant_id>/notes', methods=['GET', 'POST'])
@login_required
def plant_notes(plant_id):
    plant = Plant.query.filter_by(id=plant_id, user_id=current_user.id).first()
    if not plant:
        return jsonify({'success': False, 'message': '植物不存在'}), 404
    
    if request.method == 'GET':
        notes = GrowthNote.query.filter_by(plant_id=plant_id).order_by(GrowthNote.created_at.desc()).all()
        result = []
        for note in notes:
            result.append({
                'id': note.id,
                'content': note.content,
                'created_at': note.created_at.strftime('%Y-%m-%d %H:%M:%S'),
                'updated_at': note.updated_at.strftime('%Y-%m-%d %H:%M:%S')
            })
        return jsonify(result)
    
    if request.method == 'POST':
        data = request.get_json()
        note = GrowthNote(
            user_id=current_user.id,
            plant_id=plant_id,
            content=data.get('content', '')
        )
        db.session.add(note)
        db.session.commit()
        return jsonify({
            'success': True,
            'message': '笔记添加成功',
            'note_id': note.id
        }), 201

@api.route('/notes/<int:note_id>', methods=['PUT', 'DELETE'])
@login_required
def note_detail(note_id):
    note = GrowthNote.query.filter_by(id=note_id, user_id=current_user.id).first()
    if not note:
        return jsonify({'success': False, 'message': '笔记不存在'}), 404
    
    if request.method == 'PUT':
        data = request.get_json()
        note.content = data.get('content', note.content)
        db.session.commit()
        return jsonify({'success': True, 'message': '笔记更新成功'})
    
    if request.method == 'DELETE':
        db.session.delete(note)
        db.session.commit()
        return jsonify({'success': True, 'message': '笔记已删除'})

@api.route('/plants/<int:plant_id>/photos', methods=['GET', 'POST'])
@login_required
def plant_photos(plant_id):
    plant = Plant.query.filter_by(id=plant_id, user_id=current_user.id).first()
    if not plant:
        return jsonify({'success': False, 'message': '植物不存在'}), 404
    
    if request.method == 'GET':
        photos = PlantPhoto.query.filter_by(plant_id=plant_id).order_by(PlantPhoto.taken_at.desc()).all()
        result = []
        for photo in photos:
            result.append({
                'id': photo.id,
                'image_path': f'/static/uploads/{photo.image_path}',
                'caption': photo.caption,
                'taken_at': photo.taken_at.strftime('%Y-%m-%d %H:%M:%S')
            })
        return jsonify(result)
    
    if request.method == 'POST':
        if 'photo' not in request.files:
            return jsonify({'success': False, 'message': '没有上传文件'}), 400
        
        file = request.files['photo']
        if file.filename == '':
            return jsonify({'success': False, 'message': '没有选择文件'}), 400
        
        if file and allowed_file(file.filename, current_app.config):
            filename = secure_filename(f"{current_user.id}_{plant_id}_{datetime.now().timestamp()}_{file.filename}")
            filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)
            
            photo = PlantPhoto(
                plant_id=plant_id,
                image_path=filename,
                caption=request.form.get('caption', '')
            )
            taken_at = request.form.get('taken_at')
            if taken_at:
                photo.taken_at = datetime.strptime(taken_at, '%Y-%m-%d %H:%M:%S')
            
            db.session.add(photo)
            db.session.commit()
            
            return jsonify({
                'success': True,
                'message': '照片上传成功',
                'photo_id': photo.id
            }), 201
        
        return jsonify({'success': False, 'message': '文件类型不允许'}), 400

@api.route('/photos/<int:photo_id>', methods=['DELETE'])
@login_required
def delete_photo(photo_id):
    photo = PlantPhoto.query.get(photo_id)
    if not photo:
        return jsonify({'success': False, 'message': '照片不存在'}), 404
    
    plant = Plant.query.filter_by(id=photo.plant_id, user_id=current_user.id).first()
    if not plant:
        return jsonify({'success': False, 'message': '无权限删除此照片'}), 403
    
    filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], photo.image_path)
    if os.path.exists(filepath):
        os.remove(filepath)
    
    db.session.delete(photo)
    db.session.commit()
    
    return jsonify({'success': True, 'message': '照片已删除'})

@api.route('/alerts')
@login_required
def get_alerts():
    read = request.args.get('read', type=bool)
    query = Alert.query.filter_by(user_id=current_user.id)
    
    if read is not None:
        query = query.filter_by(is_read=read)
    
    alerts = query.order_by(Alert.created_at.desc()).all()
    result = []
    for alert in alerts:
        result.append({
            'id': alert.id,
            'alert_type': alert.alert_type,
            'severity': alert.severity,
            'title': alert.title,
            'message': alert.message,
            'is_read': alert.is_read,
            'created_at': alert.created_at.strftime('%Y-%m-%d %H:%M:%S')
        })
    return jsonify(result)

@api.route('/alerts/<int:alert_id>/read', methods=['POST'])
@login_required
def mark_alert_read(alert_id):
    alert = Alert.query.filter_by(id=alert_id, user_id=current_user.id).first()
    if not alert:
        return jsonify({'success': False, 'message': '警报不存在'}), 404
    
    alert.is_read = True
    db.session.commit()
    return jsonify({'success': True, 'message': '标记已读成功'})

def generate_initial_sensor_data(plant_id):
    now = datetime.utcnow()
    for i in range(24):
        timestamp = now - timedelta(hours=i)
        sensor_data = SensorData(
            plant_id=plant_id,
            timestamp=timestamp,
            soil_moisture=round(random.uniform(40, 70), 1),
            soil_temperature=round(random.uniform(18, 28), 1),
            soil_ph=round(random.uniform(5.5, 7.5), 1),
            soil_nutrient_n=round(random.uniform(30, 80), 1),
            soil_nutrient_p=round(random.uniform(20, 60), 1),
            soil_nutrient_k=round(random.uniform(25, 70), 1),
            ambient_humidity=round(random.uniform(50, 80), 1),
            ambient_temperature=round(random.uniform(20, 30), 1),
            sunlight_intensity=round(random.uniform(2000, 8000), 1) if 6 <= timestamp.hour <= 18 else 0
        )
        db.session.add(sensor_data)
    db.session.commit()

def allowed_file(filename, config):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in config['ALLOWED_EXTENSIONS']

@api.route('/weather/current')
@login_required
def get_current_weather():
    lat = request.args.get('lat', current_user.location_lat, type=float)
    lng = request.args.get('lng', current_user.location_lng, type=float)
    
    weather = weather_service.get_current_weather(lat, lng)
    return jsonify(weather)

@api.route('/weather/forecast')
@login_required
def get_weather_forecast():
    lat = request.args.get('lat', current_user.location_lat, type=float)
    lng = request.args.get('lng', current_user.location_lng, type=float)
    days = request.args.get('days', 7, type=int)
    
    forecast = weather_service.get_forecast(lat, lng, days)
    return jsonify(forecast)

@api.route('/plants/<int:plant_id>/recommendations')
@login_required
def get_plant_recommendations(plant_id):
    plant = Plant.query.filter_by(id=plant_id, user_id=current_user.id).first()
    if not plant:
        return jsonify({'success': False, 'message': '植物不存在'}), 404
    
    sensor_data_list = SensorData.query.filter_by(plant_id=plant_id).order_by(SensorData.timestamp.desc()).limit(24).all()
    sensor_data_list = list(reversed(sensor_data_list))
    
    lat = plant.location_lat or current_user.location_lat
    lng = plant.location_lng or current_user.location_lng
    weather_forecast = weather_service.get_forecast(lat, lng, 3)
    
    recommendations = recommendation_engine.generate_recommendations(plant, sensor_data_list, weather_forecast)
    
    latest_sensor = sensor_data_list[-1] if sensor_data_list else None
    health_score = growth_model.calculate_health_score(plant, latest_sensor)
    
    microclimate_advice = []
    if latest_sensor:
        microclimate_advice = recommendation_engine.generate_microclimate_advice(plant, {
            'temperature': latest_sensor.ambient_temperature,
            'humidity': latest_sensor.ambient_humidity,
            'sunlight_hours': plant.variety.sunlight_hours if plant.variety else 6
        })
    
    return jsonify({
        'plant_id': plant_id,
        'health_score': health_score,
        'recommendations': recommendations,
        'microclimate_advice': microclimate_advice
    })
