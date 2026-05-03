from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_cors import CORS
from flask_socketio import SocketIO
from config import Config
import os

db = SQLAlchemy()
login_manager = LoginManager()
login_manager.login_view = 'auth.login'
login_manager.login_message = '请先登录'
socketio = SocketIO(cors_allowed_origins="*")

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    
    db.init_app(app)
    login_manager.init_app(app)
    CORS(app, supports_credentials=True)
    socketio.init_app(app, message_queue=app.config.get('SOCKETIO_MESSAGE_QUEUE'))
    
    from app.main import main as main_blueprint
    app.register_blueprint(main_blueprint)
    
    from app.auth import auth as auth_blueprint
    app.register_blueprint(auth_blueprint, url_prefix='/auth')
    
    from app.api import api as api_blueprint
    app.register_blueprint(api_blueprint, url_prefix='/api')
    
    from app.community import community as community_blueprint
    app.register_blueprint(community_blueprint, url_prefix='/community')
    
    from app.admin import admin as admin_blueprint
    app.register_blueprint(admin_blueprint, url_prefix='/admin')
    
    with app.app_context():
        db.create_all()
        from app.models import User, Plant, PlantVariety
        if not PlantVariety.query.first():
            init_plant_varieties()
    
    return app

def init_plant_varieties():
    varieties = [
        {'name': '番茄', 'scientific_name': 'Solanum lycopersicum', 'optimal_temp_min': 18, 'optimal_temp_max': 28, 
         'optimal_humidity_min': 60, 'optimal_humidity_max': 80, 'watering_frequency_days': 2, 'sunlight_hours': 6,
         'growth_days': 90, 'description': '喜温暖湿润，需充足阳光'},
        {'name': '罗勒', 'scientific_name': 'Ocimum basilicum', 'optimal_temp_min': 20, 'optimal_temp_max': 30, 
         'optimal_humidity_min': 50, 'optimal_humidity_max': 70, 'watering_frequency_days': 3, 'sunlight_hours': 6,
         'growth_days': 60, 'description': '香草植物，喜温暖干燥'},
        {'name': '生菜', 'scientific_name': 'Lactuca sativa', 'optimal_temp_min': 15, 'optimal_temp_max': 25, 
         'optimal_humidity_min': 65, 'optimal_humidity_max': 85, 'watering_frequency_days': 2, 'sunlight_hours': 4,
         'growth_days': 45, 'description': '喜凉爽湿润，避免高温'},
        {'name': '辣椒', 'scientific_name': 'Capsicum annuum', 'optimal_temp_min': 20, 'optimal_temp_max': 30, 
         'optimal_humidity_min': 55, 'optimal_humidity_max': 75, 'watering_frequency_days': 3, 'sunlight_hours': 6,
         'growth_days': 80, 'description': '喜温暖，耐干旱'},
        {'name': '黄瓜', 'scientific_name': 'Cucumis sativus', 'optimal_temp_min': 22, 'optimal_temp_max': 32, 
         'optimal_humidity_min': 70, 'optimal_humidity_max': 90, 'watering_frequency_days': 1, 'sunlight_hours': 6,
         'growth_days': 60, 'description': '喜高温高湿，需充足水分'},
        {'name': '草莓', 'scientific_name': 'Fragaria × ananassa', 'optimal_temp_min': 15, 'optimal_temp_max': 25, 
         'optimal_humidity_min': 60, 'optimal_humidity_max': 80, 'watering_frequency_days': 2, 'sunlight_hours': 5,
         'growth_days': 120, 'description': '喜凉爽，需充足阳光'},
        {'name': '薄荷', 'scientific_name': 'Mentha canadensis', 'optimal_temp_min': 15, 'optimal_temp_max': 28, 
         'optimal_humidity_min': 55, 'optimal_humidity_max': 80, 'watering_frequency_days': 2, 'sunlight_hours': 4,
         'growth_days': 40, 'description': '适应性强，喜湿润环境'},
        {'name': '茄子', 'scientific_name': 'Solanum melongena', 'optimal_temp_min': 20, 'optimal_temp_max': 30, 
         'optimal_humidity_min': 60, 'optimal_humidity_max': 80, 'watering_frequency_days': 2, 'sunlight_hours': 6,
         'growth_days': 85, 'description': '喜高温，需充足阳光'},
    ]
    
    for v in varieties:
        variety = PlantVariety(**v)
        db.session.add(variety)
    db.session.commit()
