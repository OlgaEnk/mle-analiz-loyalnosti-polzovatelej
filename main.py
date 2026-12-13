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
    
    print("Предобработка данных...")
    df_processed = processor.preprocess_data(df)
    
    # 4. Создание профилей
    print("Создание профилей пользователей...")
    user_profiles = processor.create_user_profiles(df_processed)
    
    # 5. Расчет всех метрик (ВСЕ ВЫЧИСЛЕНИЯ ТЕПЕРЬ В КЛАССЕ)
    print("Расчет метрик...")
    overall_rate, event_retention, corr_matrix = processor.calculate_retention_and_correlations(user_profiles)
    
    # Вызываем новые методы класса
    avg_revenue, median_tickets, median_check_returned, median_check_one = processor.calculate_financial_metrics(user_profiles, df_processed)
    device_ret, region_ret, weekday_ret = processor.analyze_retention_by_segments(user_profiles)
    
    # 6. Вывод краткого отчета (ТОЛЬКО ВЫВОД, БЕЗ РАСЧЕТОВ)
    print("\n" + "="*60)
    print("КРАТКИЙ ИТОГОВЫЙ ОТЧЕТ")
    print("="*60)
    
    print(f"Всего пользователей в очищенной выборке: {len(user_profiles)}")
    print(f"Средняя доля возвратов (Retention): {overall_rate:.2%}")
    
    print(f"Средняя выручка с заказа: {avg_revenue:.2f} руб.")
    print(f"Медианное количество билетов в заказе: {median_tickets}")
    
    print(f"\nМедиана среднего чека у вернувшихся (2+ заказа): {median_check_returned:.2f} руб.")
    print(f"Медиана среднего чека у 'одноразовых': {median_check_one:.2f} руб.")
    
    print("\nТоп-3 типа мероприятий по возврату:")
    print(event_retention.head(3))
    
    print("\nВозвраты по устройствам:")
    print(device_ret)
    
    print("\nВозвраты по топ-10 регионов:")
    print(region_ret)
    
    print("\nВозвраты по дням недели:")
    print(weekday_ret)
    
    print("\nКорреляция с числом заказов (total_orders):")
    print(corr_matrix['total_orders'].sort_values(ascending=False))
    
    print("="*60)
    print("Работа успешно завершена!")

if __name__ == "__main__":
    main()


