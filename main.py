import os
from src.processing import DataProcessor

def main():
    print("Запуск приложения...")
    
    # 1. Инициализация
    processor = DataProcessor()
    processor.connect_to_db()
    
    # 2. SQL-запрос для получения данных
    query = """
    SELECT 
        p.user_id,
        p.device_type_canonical,
        p.order_id,
        p.created_dt_msk AS order_dt,
        p.created_ts_msk AS order_ts,
        p.currency_code,
        p.revenue,
        p.tickets_count,
        EXTRACT(DAY FROM (p.created_dt_msk - LAG(p.created_dt_msk) OVER (PARTITION BY p.user_id ORDER BY p.created_dt_msk))) AS days_since_prev,
        e.event_id,
        e.event_name_code AS event_name,
        e.event_type_main,
        p.service_name,
        r.region_name,
        c.city_name
    FROM afisha.purchases p
    INNER JOIN afisha.events e ON p.event_id = e.event_id
    INNER JOIN afisha.city c ON e.city_id = c.city_id
    INNER JOIN afisha.regions r ON c.region_id = r.region_id
    WHERE p.device_type_canonical IN ('mobile', 'desktop')
      AND e.event_type_main != 'фильм'
    ORDER BY p.user_id;
    """
    
    # 3. Загрузка и предобработка
    print("Загрузка данных из БД...")
    df = processor.load_data_from_db(query)
    print(f"Строк после загрузки из БД: {len(df)}")
    
    print("Предобработка данных...")
    df_processed = processor.preprocess_data(df)
    print(f"Строк после предобработки: {len(df_processed)}")
    
    # 4. Создание профилей
    print("Создание профилей пользователей...")
    user_profiles = processor.create_user_profiles(df_processed)
    print(f"Пользователей после фильтрации: {len(user_profiles)}")
    
    # 5. Расчет метрик
    print("Расчет метрик и корреляций...")
    overall_rate, event_retention, corr_matrix = processor.calculate_retention_and_correlations(user_profiles)
    
    # 6. Вывод краткого отчета
    print("\n" + "="*60)
    print("КРАТКИЙ ИТОГОВЫЙ ОТЧЕТ")
    print("="*60)
    
    print(f"Всего пользователей в очищенной выборке: {len(user_profiles)}")
    print(f"Средняя доля возвратов (Retention): {overall_rate:.2%}")
    
    avg_revenue = user_profiles['avg_revenue_rub'].mean()
    median_tickets = df_processed['tickets_count'].median()
    print(f"Средняя выручка с заказа: {avg_revenue:.2f} руб.")
    print(f"Медианное количество билетов в заказе: {median_tickets}")
    
    median_check_returned = user_profiles[user_profiles['is_two'] == 1]['avg_revenue_rub'].median()
    median_check_one = user_profiles[user_profiles['is_two'] == 0]['avg_revenue_rub'].median()
    print(f"\nМедиана среднего чека у вернувшихся (2+ заказа): {median_check_returned:.2f} руб.")
    print(f"Медиана среднего чека у 'одноразовых': {median_check_one:.2f} руб.")
    
    print("\nТоп-3 типа мероприятий по возврату:")
    print(event_retention.head(3))
    
    print("\nКорреляция с числом заказов (total_orders):")
    print(corr_matrix['total_orders'].sort_values(ascending=False))
    
    print("="*60)
    print("Работа успешно завершена!")

if __name__ == "__main__":
    main()
    

