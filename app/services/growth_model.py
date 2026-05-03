from datetime import datetime, timedelta
from app import db
from app.models import Plant, PlantVariety, SensorData, User
from app.services.weather_service import weather_service
import math

class GrowthStage:
    SEEDLING = 'seedling'
    VEGETATIVE = 'vegetative'
    FLOWERING = 'flowering'
    FRUITING = 'fruiting'
    MATURE = 'mature'

GROWTH_STAGES = [
    {'stage': GrowthStage.SEEDLING, 'min_percent': 0, 'max_percent': 15},
    {'stage': GrowthStage.VEGETATIVE, 'min_percent': 15, 'max_percent': 45},
    {'stage': GrowthStage.FLOWERING, 'min_percent': 45, 'max_percent': 70},
    {'stage': GrowthStage.FRUITING, 'min_percent': 70, 'max_percent': 95},
    {'stage': GrowthStage.MATURE, 'min_percent': 95, 'max_percent': 100}
]

class PlantGrowthModel:
    def calculate_growth_stage(self, progress_percent):
        for stage_info in GROWTH_STAGES:
            if stage_info['min_percent'] <= progress_percent < stage_info['max_percent']:
                return stage_info['stage']
        return GrowthStage.MATURE
    
    def calculate_health_score(self, plant, sensor_data, weather_data=None):
        variety = plant.variety
        if not variety:
            return 80
        
        score = 100
        
        if sensor_data:
            temp_score = self._calculate_temperature_score(
                sensor_data.ambient_temperature,
                variety.optimal_temp_min,
                variety.optimal_temp_max
            )
            score *= temp_score / 100
            
            moisture_score = self._calculate_moisture_score(sensor_data.soil_moisture)
            score *= moisture_score / 100
            
            humidity_score = self._calculate_humidity_score(
                sensor_data.ambient_humidity,
                variety.optimal_humidity_min,
                variety.optimal_humidity_max
            )
            score *= humidity_score / 100
        
        if plant.last_watered:
            days_since_watered = (datetime.utcnow() - plant.last_watered).total_seconds() / 86400
            if days_since_watered > variety.watering_frequency_days * 1.5:
                score *= 0.85
        
        return round(score, 1)
    
    def _calculate_temperature_score(self, temp, min_optimal, max_optimal):
        if min_optimal <= temp <= max_optimal:
            return 100
        
        if temp < min_optimal:
            diff = min_optimal - temp
            if diff > 10:
                return 40
            return 100 - diff * 6
        
        diff = temp - max_optimal
        if diff > 15:
            return 50
        return 100 - diff * 3
    
    def _calculate_moisture_score(self, moisture):
        if 50 <= moisture <= 80:
            return 100
        if 30 <= moisture < 50:
            return 90 - (50 - moisture) * 0.5
        if 80 < moisture <= 90:
            return 90 - (moisture - 80) * 0.5
        if moisture < 30:
            return max(50, 60 - (30 - moisture) * 2)
        return max(50, 60 - (moisture - 90) * 2)
    
    def _calculate_humidity_score(self, humidity, min_optimal, max_optimal):
        if min_optimal <= humidity <= max_optimal:
            return 100
        
        if humidity < min_optimal:
            diff = min_optimal - humidity
            return max(60, 100 - diff * 1.5)
        
        diff = humidity - max_optimal
        return max(60, 100 - diff * 1.2)

class RecommendationEngine:
    def __init__(self):
        self.growth_model = PlantGrowthModel()
    
    def generate_recommendations(self, plant, sensor_data_list, weather_forecast=None):
        recommendations = []
        variety = plant.variety
        if not variety:
            return recommendations
        
        latest_sensor = sensor_data_list[-1] if sensor_data_list else None
        
        water_rec = self._watering_recommendation(plant, latest_sensor, weather_forecast)
        if water_rec:
            recommendations.append(water_rec)
        
        shade_rec = self._shading_recommendation(plant, weather_forecast)
        if shade_rec:
            recommendations.append(shade_rec)
        
        fertilizer_rec = self._fertilizer_recommendation(plant, latest_sensor)
        if fertilizer_rec:
            recommendations.append(fertilizer_rec)
        
        pest_rec = self._pest_recommendation(plant, latest_sensor, weather_forecast)
        if pest_rec:
            recommendations.append(pest_rec)
        
        growth_rec = self._growth_stage_recommendation(plant)
        if growth_rec:
            recommendations.append(growth_rec)
        
        return recommendations
    
    def _watering_recommendation(self, plant, sensor_data, weather_forecast):
        variety = plant.variety
        action = 'water'
        priority = 'normal'
        
        needs_water = False
        urgency = 0
        reason = ''
        
        if sensor_data and sensor_data.soil_moisture < 40:
            needs_water = True
            urgency = 2 if sensor_data.soil_moisture < 30 else 1
            reason = f'当前土壤湿度为{sensor_data.soil_moisture}%，低于最佳范围'
        
        if plant.last_watered:
            days_since = (datetime.utcnow() - plant.last_watered).total_seconds() / 86400
            if days_since > variety.watering_frequency_days:
                needs_water = True
                urgency = max(urgency, 1 if days_since < variety.watering_frequency_days * 1.5 else 2)
                if not reason:
                    reason = f'距离上次浇水已超过{variety.watering_frequency_days}天'
        
        if weather_forecast:
            rain_expected = any(
                '雨' in f.get('description', '') or '雷' in f.get('description', '')
                for f in weather_forecast[:3]
            )
            if rain_expected:
                if needs_water and urgency < 2:
                    return {
                        'type': 'water_rain',
                        'priority': 'low',
                        'title': '预计有雨，可延迟浇水',
                        'message': '根据天气预报，近期可能有降雨。您可以观察天气变化后再决定是否浇水。'
                    }
        
        if needs_water:
            priority = 'high' if urgency >= 2 else 'normal'
            return {
                'type': 'water',
                'priority': priority,
                'title': '建议浇水',
                'message': f'{reason}。建议为{plant.custom_name or variety.name}适量浇水。'
            }
        
        return None
    
    def _shading_recommendation(self, plant, weather_forecast):
        variety = plant.variety
        
        if not weather_forecast:
            return None
        
        high_temp_days = []
        for forecast in weather_forecast[:3]:
            temp = forecast.get('temp_max', 0)
            if temp > variety.optimal_temp_max + 5:
                high_temp_days.append({
                    'date': forecast.get('timestamp', '')[:10],
                    'temp': temp
                })
        
        if high_temp_days:
            return {
                'type': 'shade',
                'priority': 'normal',
                'title': '建议遮阴',
                'message': f'未来几天预计将出现高温（最高{max(d["temp"] for d in high_temp_days)}°C）。建议在正午时段为{plant.custom_name or variety.name}提供适当遮阴，避免烈日暴晒。'
            }
        
        return None
    
    def _fertilizer_recommendation(self, plant, sensor_data):
        variety = plant.variety
        
        if plant.last_fertilized:
            days_since = (datetime.utcnow() - plant.last_fertilized).total_seconds() / 86400
            if days_since < 14:
                return None
        
        progress = plant.get_growth_progress()
        stage = self.growth_model.calculate_growth_stage(progress)
        
        needs_fertilizer = False
        fertilizer_type = '通用肥'
        message = ''
        
        if stage == GrowthStage.VEGETATIVE:
            needs_fertilizer = True
            fertilizer_type = '氮肥'
            message = f'{plant.custom_name or variety.name}处于营养生长阶段，建议施加{fertilizer_type}促进茎叶生长。'
        elif stage == GrowthStage.FLOWERING:
            needs_fertilizer = True
            fertilizer_type = '磷肥'
            message = f'{plant.custom_name or variety.name}处于开花阶段，建议施加{fertilizer_type}促进开花结果。'
        elif stage == GrowthStage.FRUITING:
            needs_fertilizer = True
            fertilizer_type = '钾肥'
            message = f'{plant.custom_name or variety.name}处于结果阶段，建议施加{fertilizer_type}促进果实发育。'
        
        if sensor_data:
            if sensor_data.soil_nutrient_n and sensor_data.soil_nutrient_n < 30:
                needs_fertilizer = True
                message = f'检测到土壤氮含量较低（{sensor_data.soil_nutrient_n}），建议补充氮肥。'
        
        if needs_fertilizer:
            return {
                'type': 'fertilize',
                'priority': 'low',
                'title': '建议施肥',
                'message': message
            }
        
        return None
    
    def _pest_recommendation(self, plant, sensor_data, weather_forecast):
        if sensor_data and sensor_data.ambient_humidity > 85 and sensor_data.ambient_temperature > 25:
            return {
                'type': 'pest',
                'priority': 'normal',
                'title': '虫害预防提醒',
                'message': f'当前环境高湿高温（湿度{sensor_data.ambient_humidity}%，温度{sensor_data.ambient_temperature}°C），是病虫害高发期。建议定期检查{plant.custom_name or plant.variety.name}的叶片背面和茎部，及时发现并处理病虫害。'
            }
        return None
    
    def _growth_stage_recommendation(self, plant):
        progress = plant.get_growth_progress()
        stage = self.growth_model.calculate_growth_stage(progress)
        
        stage_names = {
            GrowthStage.SEEDLING: '幼苗期',
            GrowthStage.VEGETATIVE: '营养生长期',
            GrowthStage.FLOWERING: '开花期',
            GrowthStage.FRUITING: '结果期',
            GrowthStage.MATURE: '成熟期'
        }
        
        stage_tips = {
            GrowthStage.SEEDLING: '保持土壤湿润但不过湿，避免强光直射。',
            GrowthStage.VEGETATIVE: '确保充足光照和水分，可适当增加氮肥促进生长。',
            GrowthStage.FLOWERING: '注意观察花朵开放情况，此时需要更多磷钾肥。',
            GrowthStage.FRUITING: '果实发育期，确保充足水分和养分，注意观察病虫害。',
            GrowthStage.MATURE: '植物已成熟，可以准备收获。'
        }
        
        return {
            'type': 'info',
            'priority': 'low',
            'title': f'当前生长阶段：{stage_names.get(stage, "未知")}',
            'message': f'{plant.custom_name or plant.variety.name}目前处于{stage_names.get(stage, "未知")}（生长进度{progress}%）。{stage_tips.get(stage, "")}'
        }
    
    def generate_microclimate_advice(self, plant, local_conditions):
        advice = []
        variety = plant.variety
        
        temp = local_conditions.get('temperature', 20)
        humidity = local_conditions.get('humidity', 60)
        sunlight = local_conditions.get('sunlight_hours', 6)
        
        if temp < variety.optimal_temp_min:
            advice.append({
                'action': 'insulate',
                'message': f'当前温度（{temp}°C）低于{variety.name}的最佳生长温度范围（{variety.optimal_temp_min}-{variety.optimal_temp_max}°C）。建议使用保温膜或移动到温暖位置。'
            })
        elif temp > variety.optimal_temp_max:
            advice.append({
                'action': 'cool',
                'message': f'当前温度（{temp}°C）高于{variety.name}的最佳生长温度范围（{variety.optimal_temp_min}-{variety.optimal_temp_max}°C）。建议增加通风或适当遮阴。'
            })
        
        if humidity < variety.optimal_humidity_min:
            advice.append({
                'action': 'humidify',
                'message': f'当前湿度（{humidity}%）低于{variety.name}的最佳湿度范围。可通过喷雾或放置水盘增加周围湿度。'
            })
        elif humidity > variety.optimal_humidity_max:
            advice.append({
                'action': 'dehumidify',
                'message': f'当前湿度（{humidity}%）高于{variety.name}的最佳湿度范围。建议增加通风，减少病害风险。'
            })
        
        if sunlight < variety.sunlight_hours - 1:
            advice.append({
                'action': 'more_sun',
                'message': f'当前光照时间（{sunlight}小时）少于{variety.name}的需求（{variety.sunlight_hours}小时）。建议移动到光照更充足的位置。'
            })
        
        return advice

growth_model = PlantGrowthModel()
recommendation_engine = RecommendationEngine()
