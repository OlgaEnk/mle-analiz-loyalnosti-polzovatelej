import os
import pandas as pd
from sqlalchemy import create_engine
from dotenv import load_dotenv
from phik import phik_matrix

import pathlib

# Явно указываем путь к .env (на уровень выше папки src)
env_path = pathlib.Path(__file__).parent.parent / '.env'
load_dotenv(dotenv_path=env_path)

class DataProcessor:
    def __init__(self):
        """Инициализация класса, загрузка конфигурации БД."""
        self.db_config = {
            'user': os.getenv('DB_USER'),
            'pwd': os.getenv('DB_PWD'),
            'host': os.getenv('DB_HOST'),
            'port': int(os.getenv('DB_PORT')),  # Приводим порт к числу
            'db': os.getenv('DB_NAME')
        }
        self.engine = None

    def connect_to_db(self):
        """Создание подключения к базе данных."""
        connection_string = 'postgresql+psycopg2://{}:{}@{}:{}/{}'.format(
            self.db_config['user'],
            self.db_config['pwd'],
            self.db_config['host'],
            self.db_config['port'],
            self.db_config['db']
        )
        self.engine = create_engine(connection_string)
        return self.engine

    def load_data_from_db(self, query):
        """Загрузка данных из БД по SQL-запросу."""
        if self.engine is None:
            self.connect_to_db()
        df = pd.read_sql_query(query, con=self.engine)
        return df

    def load_currency_data(self, file_path='data/final_tickets_tenge_df.csv'):
        """Загрузка файла с курсами валют."""
        df_currency = pd.read_csv(file_path)
        return df_currency

    def preprocess_data(self, df):
        """Предобработка данных: очистка, конвертация валют, фильтрация выбросов."""
        # 1. Приведение дат к типу datetime
        df['order_dt'] = pd.to_datetime(df['order_dt'])
        
        # 2. Загрузка курсов и слияние (для конвертации)
        df_currency = self.load_currency_data()
        df_currency['data'] = pd.to_datetime(df_currency['data'])
        
        # Объединяем данные по дате
        df = df.merge(df_currency, left_on='order_dt', right_on='data', how='left')
        
        # 3. Расчет выручки в рублях
        df['revenue_rub'] = df.apply(
            lambda row: row['revenue'] if row['currency_code'] == 'rub'
            else row['revenue'] * (row['curs'] / row['nominal']),
            axis=1
        )
        
        # Удаляем лишние столбцы после слияния
        df = df.drop(columns=['data', 'nominal', 'curs', 'cdx'], errors='ignore')
        
        # 4. Очистка от дубликатов
        content_cols = [
            'user_id', 'device_type_canonical', 'order_dt', 'order_ts', 
            'currency_code', 'revenue', 'tickets_count', 'event_id'
        ]
        df = df.drop_duplicates(subset=content_cols, keep='first').reset_index(drop=True)
        
        # 5. Фильтрация выбросов по выручке (99-й перцентиль)
        percentile_99 = df['revenue_rub'].quantile(0.99)
        df = df[df['revenue_rub'] <= percentile_99]
        
        return df

    def create_user_profiles(self, df):
        """Создание профилей пользователей для анализа Retention."""
        # Сортируем для корректной работы метода .first()
        df = df.sort_values(by=['user_id', 'order_ts']).reset_index(drop=True)
        
        user_profile = df.groupby('user_id').agg(
            first_order_dt=('order_dt', 'min'),
            last_order_dt=('order_dt', 'max'),
            first_device=('device_type_canonical', 'first'),
            first_region=('region_name', 'first'),
            first_event_type=('event_type_main', 'first'),
            total_orders=('order_id', 'count'),
            avg_revenue_rub=('revenue_rub', 'mean'),
            avg_days_since_prev=('days_since_prev', 'mean')
        ).reset_index()
        
        # Создаем признак is_two (совершил ли пользователь 2 и более заказа)
        user_profile['is_two'] = (user_profile['total_orders'] >= 2).astype(int)
        
        # 1. Удаляем отрицательную среднюю выручку
        user_profile = user_profile[user_profile['avg_revenue_rub'] >= 0]
        
        # 2. Считаем 95-й перцентиль от ОЧИЩЕННОГО профиля
        percentile_95_orders = user_profile['total_orders'].quantile(0.95)
        user_profile = user_profile[user_profile['total_orders'] <= percentile_95_orders]
        
        return user_profile 

    def calculate_retention_and_correlations(self, user_profile):
        """Расчет метрик удержания и корреляционный анализ."""
        # Средняя доля возвратов
        overall_return_rate = user_profile['is_two'].mean()
        
        # Группировка по типу мероприятия
        event_return = user_profile.groupby('first_event_type')['is_two'].mean().sort_values(ascending=False)
        
        # Корреляционный анализ (phi_k)
        cols_for_corr = ['total_orders', 'first_device', 'first_region', 'first_event_type', 'is_two']
        df_corr = user_profile[cols_for_corr].copy()
        corr_matrix = df_corr.phik_matrix(interval_cols=['total_orders'], njobs=1)
        
        return overall_return_rate, event_return, corr_matrix
    
    def calculate_financial_metrics(self, user_profile, df_processed):
        """Расчет средней выручки и медианных чеков."""
        # Средняя выручка (считаем по профилям, как в ноутбуке)
        avg_revenue = user_profile['avg_revenue_rub'].mean()
        # Медианное количество билетов
        median_tickets = df_processed['tickets_count'].median()
        
        # Медианы чеков для групп
        median_check_returned = user_profile[user_profile['is_two'] == 1]['avg_revenue_rub'].median()
        median_check_one = user_profile[user_profile['is_two'] == 0]['avg_revenue_rub'].median()
        
        return avg_revenue, median_tickets, median_check_returned, median_check_one

    def analyze_retention_by_segments(self, user_profile):
        """Анализ возвратов по устройствам, регионам и дням недели."""
        # 1. По устройству
        device_return = user_profile.groupby('first_device')['is_two'].agg(['mean', 'count'])
        device_return.columns = ['Доля возвратов', 'Количество пользователей']
        
        # 2. По регионам (топ-10)
        region_return = user_profile.groupby('first_region')['is_two'].agg(['mean', 'count'])
        region_return.columns = ['Доля возвратов', 'Количество пользователей']
        region_return_top10 = region_return.sort_values('Количество пользователей', ascending=False).head(10)
        
        # 3. По дням недели
        # Добавляем день недели, если его нет (переводим на русский)
        if 'first_order_weekday' not in user_profile.columns:
            weekday_translation = {
                'Monday': 'Понедельник', 'Tuesday': 'Вторник', 'Wednesday': 'Среда',
                'Thursday': 'Четверг', 'Friday': 'Пятница', 'Saturday': 'Суббота', 'Sunday': 'Воскресенье'
            }
            user_profile['first_order_weekday'] = user_profile['first_order_dt'].dt.day_name().map(weekday_translation)
            
        weekday_return = user_profile.groupby('first_order_weekday')['is_two'].agg(['mean', 'count'])
        weekday_return.columns = ['Доля возвратов', 'Количество пользователей']
        weekday_order = ['Понедельник', 'Вторник', 'Среда', 'Четверг', 'Пятница', 'Суббота', 'Воскресенье']
        weekday_return = weekday_return.reindex(weekday_order)
        
        return device_return, region_return_top10, weekday_return

    