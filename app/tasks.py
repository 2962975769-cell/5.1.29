from celery import Celery
from celery.schedules import crontab
from flask import current_app
from app import create_app, db, socketio
from app.models import Plant, Alert, User, SensorData
from app.services.weather_service import sensor_simulator, weather_service
from app.services.growth_model import recommendation_engine, growth_model
from datetime import datetime, timedelta
import os

def make_celery(app=None):
    if app is None:
        app = create_app()
    
    celery = Celery(
        app.import_name,
        broker=app.config['CELERY_BROKER_URL'],
        backend=app.config['CELERY_RESULT_BACKEND']
    )
    
    celery.conf.update(app.config)
    celery.conf.update(
        task_serializer='json',
        accept_content=['json'],
        result_serializer='json',
        timezone='Asia/Shanghai',
        enable_utc=True,
        beat_schedule={
            'sensor-data-update-every-hour': {
                'task': 'app.tasks.update_sensor_data',
                'schedule': crontab(minute=0),
            },
            'check-irrigation-every-morning': {
                'task': 'app.tasks.check_irrigation_needs',
                'schedule': crontab(hour=8, minute=0),
            },
            'check-weather-alerts-every-3-hours': {
                'task': 'app.tasks.check_weather_alerts',
                'schedule': crontab(hour='*/3'),
            },
            'generate-recommendations-every-6-hours': {
                'task': 'app.tasks.generate_recommendations_and_alerts',
                'schedule': crontab(hour='*/6'),
            }
        }
    )
    
    class ContextTask(celery.Task):
        def __call__(self, *args, **kwargs):
            with app.app_context():
                return self.run(*args, **kwargs)
    
    celery.Task = ContextTask
    return celery

celery = make_celery()

@celery.task(name='app.tasks.update_sensor_data')
def update_sensor_data():
    try:
        sensor_simulator.update_all_plants()
        return {'status': 'success', 'message': 'Sensor data updated for all plants'}
    except Exception as e:
        return {'status': 'error', 'message': str(e)}

@celery.task(name='app.tasks.check_irrigation_needs')
def check_irrigation_needs():
    try:
        plants = Plant.query.all()
        alerts_created = 0
        
        for plant in plants:
            variety = plant.variety
            if not variety:
                continue
            
            needs_water = False
            reason = ''
            
            if plant.last_watered:
                days_since = (datetime.utcnow() - plant.last_watered).total_seconds() / 86400
                if days_since > variety.watering_frequency_days:
                    needs_water = True
                    reason = f'距离上次浇水已超过{variety.watering_frequency_days}天'
            
            if needs_water:
                existing_alert = Alert.query.filter_by(
                    user_id=plant.user_id,
                    plant_id=plant.id,
                    alert_type='water',
                    is_read=False
                ).first()
                
                if not existing_alert:
                    alert = Alert(
                        user_id=plant.user_id,
                        plant_id=plant.id,
                        alert_type='water',
                        severity='warning',
                        title='自动灌溉提醒',
                        message=f'{reason}，建议为{plant.custom_name or variety.name}浇水。'
                    )
                    db.session.add(alert)
                    alerts_created += 1
        
        db.session.commit()
        return {'status': 'success', 'alerts_created': alerts_created}
    except Exception as e:
        db.session.rollback()
        return {'status': 'error', 'message': str(e)}

@celery.task(name='app.tasks.check_weather_alerts')
def check_weather_alerts():
    try:
        users = User.query.filter(User.location_lat.isnot(None)).all()
        alerts_created = 0
        
        for user in users:
            forecast = weather_service.get_forecast(user.location_lat, user.location_lng, 2)
            
            frost_risk = False
            for f in forecast[:8]:
                if f.get('temp_min', 20) < 2:
                    frost_risk = True
                    break
            
            if frost_risk:
                user_plants = Plant.query.filter_by(user_id=user.id).all()
                for plant in user_plants:
                    existing_alert = Alert.query.filter_by(
                        user_id=user.id,
                        plant_id=plant.id,
                        alert_type='temperature',
                        is_read=False
                    ).first()
                    
                    if not existing_alert:
                        alert = Alert(
                            user_id=user.id,
                            plant_id=plant.id,
                            alert_type='temperature',
                            severity='danger',
                            title='霜冻警报',
                            message=f'根据天气预报，未来48小时可能出现低温霜冻。建议为{plant.custom_name or plant.variety.name}采取保暖措施。'
                        )
                        db.session.add(alert)
                        alerts_created += 1
        
        db.session.commit()
        return {'status': 'success', 'alerts_created': alerts_created}
    except Exception as e:
        db.session.rollback()
        return {'status': 'error', 'message': str(e)}

@celery.task(name='app.tasks.generate_daily_recommendations')
def generate_daily_recommendations():
    try:
        from app import socketio
        
        plants = Plant.query.all()
        recommendations_generated = 0
        
        for plant in plants:
            lat = plant.location_lat or plant.owner.location_lat
            lng = plant.location_lng or plant.owner.location_lng
            
            weather_forecast = weather_service.get_forecast(lat, lng, 3)
            
            from app.models import SensorData
            sensor_data_list = SensorData.query.filter_by(plant_id=plant.id).order_by(
                SensorData.timestamp.desc()
            ).limit(24).all()
            sensor_data_list = list(reversed(sensor_data_list))
            
            recommendations = recommendation_engine.generate_recommendations(plant, sensor_data_list, weather_forecast)
            
            high_priority = [r for r in recommendations if r.get('priority') == 'high']
            for rec in high_priority:
                alert_type = rec.get('type', 'info')
                existing_alert = Alert.query.filter_by(
                    user_id=plant.user_id,
                    plant_id=plant.id,
                    alert_type=alert_type,
                    is_read=False
                ).first()
                
                if not existing_alert:
                    alert = Alert(
                        user_id=plant.user_id,
                        plant_id=plant.id,
                        alert_type=alert_type,
                        severity='warning' if rec.get('priority') == 'high' else 'info',
                        title=rec.get('title'),
                        message=rec.get('message')
                    )
                    db.session.add(alert)
                    recommendations_generated += 1
        
        db.session.commit()
        return {'status': 'success', 'recommendations_generated': recommendations_generated}
    except Exception as e:
        db.session.rollback()
        return {'status': 'error', 'message': str(e)}

@celery.task(name='app.tasks.test_task')
def test_task():
    return {'status': 'success', 'time': datetime.utcnow().isoformat()}

@celery.task(name='app.tasks.generate_recommendations_and_alerts')
def generate_recommendations_and_alerts():
    try:
        plants = Plant.query.all()
        total_alerts_created = 0
        total_low_health_alerts = 0
        
        for plant in plants:
            user_id = plant.user_id
            
            lat = plant.location_lat or plant.owner.location_lat
            lng = plant.location_lng or plant.owner.location_lng
            
            weather_forecast = weather_service.get_forecast(lat, lng, 3)
            
            sensor_data_list = SensorData.query.filter_by(plant_id=plant.id).order_by(
                SensorData.timestamp.desc()
            ).limit(24).all()
            sensor_data_list = list(reversed(sensor_data_list))
            
            recommendations = recommendation_engine.generate_recommendations(plant, sensor_data_list, weather_forecast)
            
            for rec in recommendations:
                alert_type = rec.get('type', 'info')
                existing_alert = Alert.query.filter_by(
                    user_id=user_id,
                    plant_id=plant.id,
                    alert_type=alert_type,
                    is_read=False
                ).first()
                
                if not existing_alert:
                    alert = Alert(
                        user_id=user_id,
                        plant_id=plant.id,
                        alert_type=alert_type,
                        severity='warning' if rec.get('priority') == 'high' else 'info',
                        title=rec.get('title'),
                        message=rec.get('message')
                    )
                    db.session.add(alert)
                    db.session.flush()
                    
                    socketio.emit('new_alert', {
                        'user_id': user_id,
                        'alert': {
                            'id': alert.id,
                            'type': alert.alert_type,
                            'severity': alert.severity,
                            'title': alert.title,
                            'message': alert.message,
                            'created_at': alert.created_at.strftime('%Y-%m-%d %H:%M:%S')
                        }
                    }, namespace='/alerts', room=f'user_{user_id}')
                    
                    total_alerts_created += 1
            
            latest_sensor = sensor_data_list[-1] if sensor_data_list else None
            health_score = growth_model.calculate_health_score(plant, latest_sensor)
            
            if health_score < 60:
                existing_health_alert = Alert.query.filter_by(
                    user_id=user_id,
                    plant_id=plant.id,
                    alert_type='health',
                    is_read=False
                ).first()
                
                if not existing_health_alert:
                    health_alert = Alert(
                        user_id=user_id,
                        plant_id=plant.id,
                        alert_type='health',
                        severity='danger',
                        title='植物健康警告',
                        message=f'{plant.custom_name or plant.variety.name}的健康评分仅为{health_score}分（低于60分预警线）。建议立即检查植物状态，查看传感器数据和环境条件，及时采取措施。'
                    )
                    db.session.add(health_alert)
                    db.session.flush()
                    
                    socketio.emit('new_alert', {
                        'user_id': user_id,
                        'alert': {
                            'id': health_alert.id,
                            'type': 'health',
                            'severity': 'danger',
                            'title': health_alert.title,
                            'message': health_alert.message,
                            'created_at': health_alert.created_at.strftime('%Y-%m-%d %H:%M:%S')
                        }
                    }, namespace='/alerts', room=f'user_{user_id}')
                    
                    total_low_health_alerts += 1
        
        db.session.commit()
        
        return {
            'status': 'success',
            'recommendation_alerts_created': total_alerts_created,
            'low_health_alerts_created': total_low_health_alerts,
            'timestamp': datetime.utcnow().isoformat()
        }
        
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Task error: {str(e)}")
        return {'status': 'error', 'message': str(e)}
