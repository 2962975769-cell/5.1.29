from app import create_app, db, socketio
from app.models import User, Plant, PlantVariety, SensorData
from app.services.weather_service import weather_service
from app.socketio_events import *

app = create_app()
weather_service.init_app(app)

with app.app_context():
    import app.socketio_events

@app.shell_context_processor
def make_shell_context():
    return {
        'db': db,
        'User': User,
        'Plant': Plant,
        'PlantVariety': PlantVariety,
        'SensorData': SensorData
    }

@app.cli.command('init-db')
def init_db():
    db.create_all()
    print('Database initialized.')

@app.cli.command('create-admin')
def create_admin():
    username = 'admin'
    email = 'admin@example.com'
    password = 'admin123'
    
    if User.query.filter_by(username=username).first():
        print('Admin user already exists.')
        return
    
    admin = User(
        username=username,
        email=email,
        is_admin=True
    )
    admin.set_password(password)
    db.session.add(admin)
    db.session.commit()
    print(f'Admin user created: {username} / {password}')

if __name__ == '__main__':
    socketio.run(app, host='0.0.0.0', port=5000, debug=True, allow_unsafe_werkzeug=True)
