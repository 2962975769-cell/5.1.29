from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin
from app import db, login_manager

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    location_lat = db.Column(db.Float, default=39.9042)
    location_lng = db.Column(db.Float, default=116.4074)
    is_admin = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    plants = db.relationship('Plant', backref='owner', lazy='dynamic', cascade='all, delete-orphan')
    notes = db.relationship('GrowthNote', backref='user', lazy='dynamic', cascade='all, delete-orphan')
    posts = db.relationship('CommunityPost', backref='author', lazy='dynamic', cascade='all, delete-orphan')
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

@login_manager.user_loader
def load_user(id):
    return User.query.get(int(id))

class PlantVariety(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), unique=True, nullable=False)
    scientific_name = db.Column(db.String(128))
    optimal_temp_min = db.Column(db.Float, default=20)
    optimal_temp_max = db.Column(db.Float, default=28)
    optimal_humidity_min = db.Column(db.Float, default=50)
    optimal_humidity_max = db.Column(db.Float, default=70)
    watering_frequency_days = db.Column(db.Integer, default=3)
    sunlight_hours = db.Column(db.Integer, default=6)
    growth_days = db.Column(db.Integer, default=60)
    description = db.Column(db.Text)
    image_url = db.Column(db.String(256))
    
    plants = db.relationship('Plant', backref='variety', lazy='dynamic')

class Plant(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    variety_id = db.Column(db.Integer, db.ForeignKey('plant_variety.id'), nullable=False)
    custom_name = db.Column(db.String(64))
    location_lat = db.Column(db.Float)
    location_lng = db.Column(db.Float)
    plant_date = db.Column(db.DateTime, default=datetime.utcnow)
    health_status = db.Column(db.String(20), default='healthy')
    last_watered = db.Column(db.DateTime)
    last_fertilized = db.Column(db.DateTime)
    current_growth_stage = db.Column(db.String(20), default='seedling')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    sensor_data = db.relationship('SensorData', backref='plant', lazy='dynamic', cascade='all, delete-orphan')
    notes = db.relationship('GrowthNote', backref='plant', lazy='dynamic', cascade='all, delete-orphan')
    photos = db.relationship('PlantPhoto', backref='plant', lazy='dynamic', cascade='all, delete-orphan')
    health_records = db.relationship('HealthRecord', backref='plant', lazy='dynamic', cascade='all, delete-orphan')
    
    def get_growth_progress(self):
        if not self.plant_date:
            return 0
        days_since_plant = (datetime.utcnow() - self.plant_date).days
        total_days = self.variety.growth_days if self.variety else 60
        progress = min(100, (days_since_plant / total_days) * 100)
        return round(progress, 1)

class SensorData(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    plant_id = db.Column(db.Integer, db.ForeignKey('plant.id'), nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    soil_moisture = db.Column(db.Float)
    soil_temperature = db.Column(db.Float)
    soil_ph = db.Column(db.Float)
    soil_nutrient_n = db.Column(db.Float)
    soil_nutrient_p = db.Column(db.Float)
    soil_nutrient_k = db.Column(db.Float)
    ambient_humidity = db.Column(db.Float)
    ambient_temperature = db.Column(db.Float)
    sunlight_intensity = db.Column(db.Float)

class GrowthNote(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    plant_id = db.Column(db.Integer, db.ForeignKey('plant.id'), nullable=False)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class PlantPhoto(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    plant_id = db.Column(db.Integer, db.ForeignKey('plant.id'), nullable=False)
    image_path = db.Column(db.String(256), nullable=False)
    caption = db.Column(db.String(256))
    taken_at = db.Column(db.DateTime, default=datetime.utcnow)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Alert(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    plant_id = db.Column(db.Integer, db.ForeignKey('plant.id'))
    alert_type = db.Column(db.String(50), nullable=False)
    severity = db.Column(db.String(20), default='info')
    title = db.Column(db.String(128), nullable=False)
    message = db.Column(db.Text, nullable=False)
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class HealthRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    plant_id = db.Column(db.Integer, db.ForeignKey('plant.id'), nullable=False)
    record_date = db.Column(db.DateTime, default=datetime.utcnow)
    health_score = db.Column(db.Float, default=100)
    issues = db.Column(db.Text)
    treatments = db.Column(db.Text)
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class CommunityPost(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title = db.Column(db.String(128), nullable=False)
    content = db.Column(db.Text, nullable=False)
    post_type = db.Column(db.String(20), default='share')
    item_type = db.Column(db.String(20))
    quantity = db.Column(db.Integer)
    location_lat = db.Column(db.Float)
    location_lng = db.Column(db.Float)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    photos = db.relationship('PostPhoto', backref='post', lazy='dynamic', cascade='all, delete-orphan')
    exchanges = db.relationship('ExchangeRecord', backref='post', lazy='dynamic', cascade='all, delete-orphan')

class PostPhoto(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    post_id = db.Column(db.Integer, db.ForeignKey('community_post.id'), nullable=False)
    image_path = db.Column(db.String(256), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class ExchangeRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    post_id = db.Column(db.Integer, db.ForeignKey('community_post.id'), nullable=False)
    requester_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    status = db.Column(db.String(20), default='pending')
    message = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
