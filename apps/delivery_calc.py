import streamlit as st
import pandas as pd
import configparser
import psycopg2
import os


def run():
            # --- НАСТРОЙКИ И ПОДКЛЮЧЕНИЕ ---
            st.title("Калькулятор стоимости доставки")

            config_path = os.path.join(os.getcwd(), "config.ini")
            config = configparser.ConfigParser()
            config.read(config_path, encoding='utf-8')

            try:
                DATABASE_CREDS = config['Database']
            except KeyError:
                st.error("Файл config.ini не найден или не содержит секцию [Database]")
                st.stop()

            @st.cache_resource(ttl=3600)
            def get_connection():
                conn = psycopg2.connect(
                    host=DATABASE_CREDS['HOST'],
                    database=DATABASE_CREDS['DATABASE'],
                    user=DATABASE_CREDS['USER'],
                    password=DATABASE_CREDS['PASSWORD']
                )
                return conn

            @st.cache_data(ttl=600)
            def load_data_safe(query, params=None):
                conn = get_connection()
                return pd.read_sql(query, conn, params=params)

            @st.cache_data(ttl=600)
            def load_data(query):
                return load_data_safe(query)

            # <-- ИЗМЕНЕНИЕ (шаг 1): расчёт вынесен в функцию.
            # Возвращает таблицу результатов для склада отправления
            # или None, если тарифов не нашлось.
            def calculate_from(start_point, cargo_data, selected_forwarders, client_name):
                results = []
                
                for point in cargo_data.keys():
                    cargo = cargo_data[point]
                    weight = cargo["weight"]
                    volume = cargo["volume"]
                    current_client = cargo.get("client", client_name)

                    for forwarder in selected_forwarders:
                        df_factor = load_data_safe(
                            """
                            SELECT DISTINCT volume_weight_factor
                            FROM v_tariffs
                            WHERE startpoint_name = %s
                              AND customer_delivery_point = %s
                              AND forwarder_name = %s
                            LIMIT 1;
                            """,
                            params=(start_point, point, forwarder)
                        )
                        if df_factor.empty:
                            continue

                        factor = df_factor['volume_weight_factor'].iloc[0]
                        chargeable_weight = max(weight, volume * factor)

                        df_tariff = load_data_safe(
                            f"""
                            SELECT price_per_kilo, min_delivery_price, additional_payment
                            FROM v_tariffs
                            WHERE startpoint_name = %s
                              AND customer_delivery_point = %s
                              AND forwarder_name = %s
                              AND {chargeable_weight} BETWEEN min_weight AND max_weight
                            LIMIT 1;
                            """,
                            params=(start_point, point, forwarder)
                        )

                        if df_tariff.empty:
                            continue

                        row = df_tariff.iloc[0]
                        price_per_kilo = row['price_per_kilo']
                        min_delivery_price = row['min_delivery_price']
                        additional_payment = row['additional_payment']

                        calculated_cost = chargeable_weight * price_per_kilo
                        cost = max(min_delivery_price, calculated_cost)

                        price_type = "По весу" if calculated_cost >= min_delivery_price else "Минимальная"
                        extra_flag = "Да, 19520 руб с НДС за 1 рейс" if additional_payment > 0 else "Нет"

                        results.append({
                            "Клиент": current_client,
                            "Склад отправления": start_point,
                            "Точка доставки": point,
                            "Экспедитор": forwarder,
                            "Фактический вес (кг)": weight,
                            "Объём (м³)": volume,
                            "Платный вес (кг)": round(chargeable_weight, 2),
                            "Тариф за кг (руб c НДС)": round (price_per_kilo * 1.22, 2),
                            "Мин. цена (руб с НДС)": round (min_delivery_price * 1.22 ,2), 
                            "Тип цены": price_type,
                            "Доп. расходы": extra_flag,
                            "Стоимость (руб с НДС)": round(cost * 1.22, 2) # НДС
                        })

                return pd.DataFrame(results) if results else None


            

            # --- ВСПОМОГАТЕЛЬНЫЕ КОНСТАНТЫ И ФУНКЦИИ ---
            EXTRA_NOTE = "⚠️ Есть доп. расходы: 19520 руб с НДС за 1 рейс"
            YELLOW_BG = "background-color: #FFF3B0"  # Мягкий жёлтый

            def has_extra(flag_value):
                """Проверяет, есть ли доп. расходы по флагу"""
                return str(flag_value).strip().lower().startswith("да")


            # --- ШАГ 1: ВЫБОР РЕЖИМА ВВОДА ---
            st.subheader("📥 Выбор режима ввода параметров груза")
            input_mode = st.radio(
                "Как будем вводить данные?",
                ["Вручную (пошагово)", "Загрузить из Excel"],
                index=0,
                help="Excel: колонки 'Клиент', 'Точка доставки', 'Фактический вес (кг)', 'Объём (м³)'"
            )

            cargo_data = {}
            selected_points = []
            excel_loaded = False
            client_name = "Не указан"

            # --- ШАГ 2: ЛОГИКА EXCEL ---
            if input_mode == "Загрузить из Excel":
                uploaded_file = st.file_uploader("Загрузите .xlsx файл", type=["xlsx"], key="excel_uploader")

                if uploaded_file is not None:
                    try:
                        df_upload = pd.read_excel(uploaded_file)
                        df_upload.columns = df_upload.columns.str.strip()

                        required_cols = ["Клиент", "Точка доставки", "Фактический вес (кг)", "Объём (м³)"]
                        missing = [c for c in required_cols if c not in df_upload.columns]

                        if missing:
                            st.error(f"Не хватает колонок: {', '.join(missing)}")
                        else:
                            df_upload = df_upload.dropna(subset=required_cols)
                            
                            # Валидация клиентов (если нужно)
                            try:
                                df_customers = load_data("SELECT customer_id, customer_name FROM customers")
                                if not df_customers.empty:
                                    valid_names = set(df_customers['customer_name'].astype(str).str.strip())
                                    invalid_clients = [c for c in df_upload['Клиент'].astype(str) if c.strip() not in valid_names]
                                    if invalid_clients:
                                        st.warning(f"⚠️ В файле найдены клиенты, которых нет в БД: {', '.join(invalid_clients[:5])}...")
                            except Exception:
                                pass # Если таблицы customers нет, просто продолжаем

                            for _, row in df_upload.iterrows():
                                point = row["Точка доставки"].strip()
                                cargo_data[point] = {
                                    "weight": float(row["Фактический вес (кг)"]),
                                    "volume": float(row["Объём (м³)"]),
                                    "client": row["Клиент"].strip()
                                }
                            selected_points = list(cargo_data.keys())
                            client_name = selected_points[0] if selected_points else "Не указан" # Заглушка
                            excel_loaded = True
                            st.success("Файл загружен!")
                    except Exception as e:
                        st.error(f"Ошибка при чтении файла: {e}")

            # --- ШАГ 3: РУЧНОЙ ВВОД (если не Excel) ---
            else:
                st.write("Введите параметры груза:")
                point_name = st.text_input("Точка доставки (например, Москва склад 1)", key="point_input")
                weight = st.number_input("Фактический вес (кг)", min_value=0.0, step=0.1, key="weight_input")
                volume = st.number_input("Объём (м³)", min_value=0.0, step=0.01, key="volume_input")
                
                if st.button("Добавить груз"):
                    if point_name and weight > 0:
                        cargo_data[point_name] = {"weight": weight, "volume": volume, "client": client_name}
                        selected_points.append(point_name)
                        st.rerun()

            if not cargo_data:
                st.info("Добавьте хотя бы один груз (вручную или через Excel), чтобы начать расчёт.")
                st.stop()


            # --- ШАГ 4: ВЫБОР СКЛАДОВ ОТПРАВЛЕНИЯ ---
            # Получаем уникальные startpoint_name из view тарифов
            df_starts = load_data("SELECT DISTINCT startpoint_name FROM v_tariffs")
            start_options = df_starts['startpoint_name'].tolist() if not df_starts.empty else []
            
            if not start_options:
                st.error("В базе нет тарифов (view v_tariffs пуст). Проверьте подключение.")
                st.stop()

            selected_starts = st.multiselect("Выберите склады отправления", options=start_options, default=start_options[:1])
            if not selected_starts:
                st.warning("Выберите хотя бы один склад отправления.")
                st.stop()

            # --- ШАГ 5: ВЫБОР ЭКСПЕДИТОРОВ ---
            df_fwd = load_data("SELECT DISTINCT forwarder_name FROM v_tariffs")
            fwd_options = df_fwd['forwarder_name'].tolist() if not df_fwd.empty else []
            selected_forwarders = st.multiselect("Выберите экспедиторов", options=fwd_options, default=fwd_options)
            if not selected_forwarders:
                st.warning("Выберите хотя бы одного экспедитора.")
                st.stop()


            # --- ЗАПУСК РАСЧЁТА ---
            if st.button("Рассчитать стоимость", type="primary"):
                st.session_state.calc_results = {}
                
                with st.spinner("Расчёт тарифов..."):
                    for start in selected_starts:
                        res_df = calculate_from(start, cargo_data, selected_forwarders, client_name)
                        st.session_state.calc_results[start] = res_df


            # --- ШАГ 6: ВЫВОД ДЕТАЛЬНЫХ РЕЗУЛЬТАТОВ ПО СКЛАДАМ ---
            if st.session_state.get("calc_results"):
                st.subheader("📄 Результаты расчёта (подробно)")
                st.caption("🟡 Жёлтым выделены строки, где тариф включает доп. расходы (19520 руб). ⚠️ — в колонке экспедитора и примечании.")

                for wh, df_wh in st.session_state["calc_results"].items():
                    if df_wh is None or df_wh.empty:
                        st.warning(f"Из «{wh}» не найдено подходящих тарифов для выбранных точек.")
                        continue

                    # 1. Создаём Styler для подсветки жёлтым
                    # Маска: где "Доп. расходы" начинается с "Да" -> красим колонку "Стоимость..."
                    mask_yellow = df_wh["Доп. расходы"].astype(str).str.startswith("Да")
                    
                    styler_wh = df_wh.style.map(
                        lambda _: YELLOW_BG,
                        subset=pd.IndexSlice[mask_yellow, ["Стоимость (руб с НДС)"]]
                    )

                    with st.expander(f"Склад: «{wh}» — {len(df_wh)} вариантов", expanded=True):
                        # 2. Выводим DataFrame с column_config для разделителей
                        st.dataframe(
                            styler_wh, 
                            use_container_width=True,
                            column_config={
                                "Платный вес (кг)": st.column_config.NumberColumn(format="%.2f"),
                                "Тариф за кг (руб c НДС)": st.column_config.NumberColumn(format="%.2f"),
                                "Мин. цена (руб с НДС)": st.column_config.NumberColumn(format="%.2f"),
                                "Стоимость (руб с НДС)": st.column_config.NumberColumn(format="%.2f"),
                            }
                        )

                        # Лучшие варианты по точкам (топ-1 по цене)
                        best_rows = df_wh.loc[
                            df_wh.groupby("Точка доставки")["Стоимость (руб с НДС)"].idxmin()
                        ]
                        
                        mask_best_yellow = best_rows["Доп. расходы"].astype(str).str.startswith("Да")
                        styler_best = best_rows.style.map(
                            lambda _: YELLOW_BG,
                            subset=pd.IndexSlice[mask_best_yellow, ["Стоимость (руб с НДС)"]]
                        )
                        
                        st.markdown("**Лучшие варианты по каждой точке (самый дешёвый):**")
                        st.dataframe(
                            styler_best,
                            use_container_width=True,
                            column_config={
                                "Платный вес (кг)": st.column_config.NumberColumn(format="%.2f"),
                                "Стоимость (руб с НДС)": st.column_config.NumberColumn(format="%.2f"),
                            }
                        )


            # --- ШАГ 8: ИТОГОВОЕ СРАВНЕНИЕ ВСЕХ СКЛАДОВ ---
            calculated_dfs = {wh: df for wh, df in st.session_state.get("calc_results", {}).items() if df is not None and not df.empty}

            if len(calculated_dfs) >= 2:
                st.divider()
                st.subheader("📊 Сравнение по точкам отправления")
                st.caption("🟡 Жёлтым выделены цены с доп. расходами. ⚠️ — рядом с именем экспедитора.")

                df_all = pd.concat(list(calculated_dfs.values()), ignore_index=True)
                warehouses = list(calculated_dfs.keys())
                all_points = df_all["Точка доставки"].unique()

                comparison_rows = []
                row_flags = []  # Хранит флаги для каждой строки, чтобы покрасить нужные колонки

                for point in all_points:
                    row_data = {"Точка доставки": point}
                    prices = []
                    extra_flags_row = []
                    point_flags_dict = {} # { "Склад А — цена...": True/False }

                    for wh in warehouses:
                        df_wh = calculated_dfs[wh]
                        df_point = df_wh[df_wh["Точка доставки"] == point]
                        price_col_name = f"{wh} — цена (руб с НДС)"

                        if df_point.empty:
                            row_data[f"{wh} — лучший экспедитор"] = "—"
                            row_data[price_col_name] = None # Число или None, не строка
                            continue

                        best = df_point.loc[df_point["Стоимость (руб с НДС)"].idxmin()]

                        # ⚠️ Только в текстовую колонку экспедитора
                        fwd_label = best["Экспедитор"]
                        is_extra = has_extra(best["Доп. расходы"])
                        
                        if is_extra:
                            fwd_label = f"{fwd_label} ⚠️"
                            extra_flags_row.append(True)
                            point_flags_dict[price_col_name] = True
                        else:
                            extra_flags_row.append(False)
                            point_flags_dict[price_col_name] = False

                        row_data[f"{wh} — лучший экспедитор"] = fwd_label
                        # Цена остаётся ЧИСЛОМ для расчётов и форматирования
                        row_data[price_col_name] = round(best["Стоимость (руб с НДС)"], 2)
                        prices.append(best["Стоимость (руб с НДС)"])

                    # Разница и лучший склад
                    if len(prices) >= 2:
                        row_data["Разница (руб)"] = round(max(prices) - min(prices), 2)
                        row_data["Выгоднее из"] = warehouses[prices.index(min(prices))]
                    elif len(prices) == 1:
                        row_data["Разница (руб)"] = 0.0
                        row_data["Выгоднее из"] = "единственный вариант"
                    else:
                        continue # Пропускаем, если нет данных

                    # Примечание (текст)
                    row_data["Примечание"] = EXTRA_NOTE if any(extra_flags_row) else ""
                    comparison_rows.append(row_data)
                    row_flags.append(point_flags_dict)

                df_comparison = pd.DataFrame(comparison_rows)

                # Подготовка конфигурации колонок для разделителей разрядов
                money_cols = [c for c in df_comparison.columns if "цена (руб с НДС)" in c or "Разница" in c]
                col_config_cmp = {c: st.column_config.NumberColumn(format="%.2f") for c in money_cols}

                # Подготовка Styler для жёлтой подсветки конкретных ячеек
                styler_cmp = df_comparison.style
                for i, flags in enumerate(row_flags):
                    for col, has_flag in flags.items():
                        if has_flag:
                            styler_cmp = styler_cmp.map(
                                lambda _: YELLOW_BG,
                                subset=pd.IndexSlice[i, [col]]
                            )

                st.dataframe(styler_cmp, use_container_width=True, column_config=col_config_cmp)

                # --- ИТОГОВАЯ ТАБЛИЦА ПО СКЛАДАМ ---
                st.subheader("💰 Итог: суммарная стоимость по всем точкам")
                totals = []
                for wh, df_wh in calculated_dfs.items():
                    best_total = df_wh.loc[
                        df_wh.groupby("Точка доставки")["Стоимость (руб с НДС)"].idxmin()
                    ]
                    totals.append({
                        "Склад отправления": wh,
                        "Итоговая стоимость (руб с НДС)": round(best_total["Стоимость (руб с НДС)"].sum(), 2),
                        "Примечание": EXTRA_NOTE if best_total["Доп. расходы"].apply(has_extra).any() else "",
                    })

                df_totals = pd.DataFrame(totals).sort_values("Итоговая стоимость (руб с НДС)")

                # Подсветка итогов
                mask_totals = df_totals["Примечание"] != ""
                styler_tot = df_totals.style.map(
                    lambda _: YELLOW_BG,
                    subset=pd.IndexSlice[mask_totals, ["Итоговая стоимость (руб с НДС)"]]
                )

                st.dataframe(
                    styler_tot,
                    use_container_width=True,
                    column_config={
                        "Итоговая стоимость (руб с НДС)": st.column_config.NumberColumn(format="%.2f")
                    }
                )

                cheapest_total = df_totals.iloc[0]
                final_sum_formatted = f"{cheapest_total['Итоговая стоимость (руб с НДС)']:,.2f}".replace(",", " ").replace(".", ",")
                
                st.success(
                    f"✅ Выгоднее отправлять из «{cheapest_total['Склад отправления']}» — "
                    f"итого {final_sum_formatted} руб. с НДС"
                )

                # Глобальное предупреждение, если хоть где-то есть доп. расходы
                any_extra = any(any(f.values()) for f in row_flags) if row_flags else False
                if any_extra:
                    st.warning(
                        "⚠️ Внимание: В некоторых вариантах присутствуют дополнительные расходы "
                        "(19520 руб с НДС за рейс). Смотрите жёлтые ячейки и колонки «Примечание».")