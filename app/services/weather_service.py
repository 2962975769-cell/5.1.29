import requests
from datetime import datetime, timedelta
from flask import current_app
import random
from app import db
from app.models import SensorData, Plant, User, Alert
from app import socketio

class WeatherService:
    def __init__(self):
        self.api_key = None
        self.base_url = None
    
    def init_app(self, app):
        self.api_key = app.config.get('WEATHER_API_KEY')
        self.base_url = app.config.get('WEATHER_BASE_URL')
    
    def get_current_weather(self, lat, lng):
        if not self.api_key or self.api_key == 'demo_key':
            return self._generate_demo_weather(lat, lng)
        
        try:
            url = f"{self.base_url}/weather"
            params = {
                'lat': lat,
                'lon': lng,
                'appid': self.api_key,
                'units': 'metric'
            }
            response = requests.get(url, params=params, timeout=10)
            if response.status_code == 200:
                data = response.json()
                return {
                    'temperature': data['main']['temp'],
                    'humidity': data['main']['humidity'],
                    'pressure': data['main']['pressure'],
                    'wind_speed': data['wind']['speed'],
                    'description': data['weather'][0]['description'],
                    'icon': data['weather'][0]['icon'],
                    'timestamp': datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
                }
        except Exception as e:
            current_app.logger.error(f"Weather API error: {e}")
        
        return self._generate_demo_weather(lat, lng)
    
    def get_forecast(self, lat, lng, days=7):
        if not self.api_key or self.api_key == 'demo_key':
            return self._generate_demo_forecast(lat, lng, days)
        
        try:
            url = f"{self.base_url}/forecast"
            params = {
                'lat': lat,
                'lon': lng,
                'appid': self.api_key,
                'units': 'metric'
            }
            response = requests.get(url, params=params, timeout=10)
            if response.status_code == 200:
                data = response.json()
                forecasts = []
                for item in data['list'][:days * 8]:
                    forecasts.append({
                        'timestamp': datetime.fromtimestamp(item['dt']).strftime('%Y-%m-%d %H:%M:%S'),
                        'temperature': item['main']['temp'],
                        'temp_min': item['main']['temp_min'],
                        'temp_max': item['main']['temp_max'],
                        'humidity': item['main']['humidity'],
                        'description': item['weather'][0]['description'],
                        'icon': item['weather'][0]['icon'],
                        'wind_speed': item['wind']['speed']
                    })
                return forecasts
        except Exception as e:
            current_app.logger.error(f"Weather forecast API error: {e}")
        
        return self._generate_demo_forecast(lat, lng, days)
    
    def _generate_demo_weather(self, lat, lng):
        base_temp = 20 + random.uniform(-5, 5)
        season_factor = 1
        
        if datetime.now().month in [12, 1, 2]:
            season_factor = -8
        elif datetime.now().month in [3, 4, 5]:
            season_factor = 0
        elif datetime.now().month in [6, 7, 8]:
            season_factor = 8
        else:
            season_factor = 0
        
        temperature = base_temp + season_factor
        
        weather_conditions = [
            ('晴', '01d'),
            ('多云', '02d'),
            ('阴天', '03d'),
            ('小雨', '10d'),
            ('雷阵雨', '11d')
        ]
        condition, icon = random.choice(weather_conditions)
        
        return {
            'temperature': round(temperature, 1),
            'humidity': round(random.uniform(40, 80), 1),
            'pressure': round(random.uniform(1000, 1030), 1),
            'wind_speed': round(random.uniform(1, 15), 1),
            'description': condition,
            'icon': icon,
            'timestamp': datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
        }
    
    def _generate_demo_forecast(self, lat, lng, days):
        forecasts = []
        now = datetime.utcnow()
        
        for day in range(days):
            for hour in range(4):
                timestamp = now + timedelta(days=day, hours=hour * 6)
                base_temp = 22 + random.uniform(-8, 8)
                hour_factor = -5 if hour == 0 or hour == 3 else 3
                
                temp_min = base_temp + hour_factor - random.uniform(2, 5)
                temp_max = base_temp + hour_factor + random.uniform(2, 5)
                
                weather_conditions = [
                    ('晴', '01d'),
                    ('多云', '02d'),
                    ('阴天', '03d'),
                    ('小雨', '10d')
                ]
                condition, icon = random.choice(weather_conditions)
                
                forecasts.append({
                    'timestamp': timestamp.strftime('%Y-%m-%d %H:%M:%S'),
                    'temperature': round((temp_min + temp_max) / 2, 1),
                    'temp_min': round(temp_min, 1),
                    'temp_max': round(temp_max, 1),
                    'humidity': round(random.uniform(40, 85), 1),
                    'description': condition,
                    'icon': icon,
                    'wind_speed': round(random.uniform(1, 12), 1)
                })
        
        return forecasts

weather_service = WeatherService()

class SensorSimulator:
    def __init__(self):
        self.variation_factor = 0.15
    
    def generate_sensor_data(self, plant):
        variety = plant.variety
        if not variety:
            return None
        
        now = datetime.utcnow()
        
        user = User.query.get(plant.user_id)
        lat = plant.location_lat or (user.location_lat if user else 39.9042)
        lng = plant.location_lng or (user.location_lng if user else 116.4074)
        
        base_temp = variety.optimal_temp_min + random.uniform(-2, 5)
        base_humidity = variety.optimal_humidity_min + random.uniform(-10, 20)
        
        hour_factor = 1
        if 6 <= now.hour <= 18:
            hour_factor = 1.1
        else:
            hour_factor = 0.9
        
        soil_moisture_base = 50
        if plant.last_watered:
            hours_since_watered = (now - plant.last_watered).total_seconds() / 3600
            soil_moisture_base = max(20, 80 - hours_since_watered * 2)
        
        sensor_data = SensorData(
            plant_id=plant.id,
            timestamp=now,
            soil_moisture=round(soil_moisture_base + random.uniform(-10, 10), 1),
            soil_temperature=round(base_temp + random.uniform(-2, 3), 1),
            soil_ph=round(random.uniform(5.5, 7.5), 1),
            soil_nutrient_n=round(random.uniform(30, 80), 1),
            soil_nutrient_p=round(random.uniform(20, 60), 1),
            soil_nutrient_k=round(random.uniform(25, 70), 1),
            ambient_humidity=round(base_humidity + random.uniform(-15, 15), 1),
            ambient_temperature=round(base_temp * hour_factor + random.uniform(-3, 4), 1),
            sunlight_intensity=round(random.uniform(2000, 8000), 1) if 6 <= now.hour <= 18 else 0
        )
        
        return sensor_data
    
    def update_all_plants(self):
        plants = Plant.query.all()
        for plant in plants:
            sensor_data = self.generate_sensor_data(plant)
            if sensor_data:
                db.session.add(sensor_data)
                self._check_alert_conditions(plant, sensor_data)
        
        db.session.commit()
    
    def _check_alert_conditions(self, plant, sensor_data):
        variety = plant.variety
        if not variety:
            return
        
        alerts = []
        
        if sensor_data.soil_moisture < 30:
            alerts.append({
                'type': 'water',
                'severity': 'warning',
                'title': '需要浇水',
                'message': f'{plant.custom_name or variety.name}的土壤湿度过低（{sensor_data.soil_moisture}%），建议浇水。'
            })
        
        if sensor_data.ambient_temperature < variety.optimal_temp_min - 5:
            alerts.append({
                'type': 'temperature',
                'severity': 'danger',
                'title': '霜冻警报',
                'message': f'当前温度（{sensor_data.ambient_temperature}°C）过低，{plant.custom_name or variety.name}可能受到霜冻威胁，建议采取保暖措施。'
            })
        elif sensor_data.ambient_temperature > variety.optimal_temp_max + 5:
            alerts.append({
                'type': 'temperature',
                'severity': 'warning',
                'title': '高温警报',
                'message': f'当前温度（{sensor_data.ambient_temperature}°C）过高，建议为{plant.custom_name or variety.name}遮阴。'
            })
        
        if sensor_data.ambient_humidity > 90 and sensor_data.ambient_temperature > 25:
            alerts.append({
                'type': 'pest',
                'severity': 'warning',
                'title': '虫害高发提醒',
                'message': f'当前高湿高温环境（湿度{sensor_data.ambient_humidity}%，温度{sensor_data.ambient_temperature}°C）适合虫害繁殖，建议检查{plant.custom_name or variety.name}是否有虫害。'
            })
        
        for alert_data in alerts:
            existing_alert = Alert.query.filter_by(
                user_id=plant.user_id,
                plant_id=plant.id,
                alert_type=alert_data['type'],
                is_read=False
            ).first()
            
            if not existing_alert:
                alert = Alert(
                    user_id=plant.user_id,
                    plant_id=plant.id,
                    alert_type=alert_data['type'],
                    severity=alert_data['severity'],
                    title=alert_data['title'],
                    message=alert_data['message']
                )
                db.session.add(alert)
                
                socketio.emit('new_alert', {
                    'user_id': plant.user_id,
                    'alert': {
                        'id': alert.id,
                        'type': alert.alert_type,
                        'severity': alert.severity,
                        'title': alert.title,
                        'message': alert.message,
                        'created_at': alert.created_at.strftime('%Y-%m-%d %H:%M:%S')
                    }
                }, namespace='/alerts')

sensor_simulator = SensorSimulator()
