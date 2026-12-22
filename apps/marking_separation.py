import csv                                                                                                                                        
import io                                                                                                                                         
import streamlit as st                                                                                                                            
import pandas as pd                                                                                                                               
import openpyxl                                                                                                                                   
                                                                                                                                                  
                                                                                                                                                  
GS = "\x1d"                                                                                                                                       
RS = "\x1e"                                                                                                                                       
                                                                                                                                                  
                                                                                                                                                  
                                                                                                                                                  
                                                                                                                                                  
def correct_code(code):                                                                                                                           
    code = code.replace("\\x1d", GS)                                                                                                              
    if len(code) == 90:                                                                                                                           
        code = code[:38] + GS + code[38:]                                                                                                         
        code = code[:45] + GS + code[45:]                                                                                                         
    return code                                                                                                                                   
                                                                                                                                                  
                                                                                                                                                  
                                                                                                                                                  
                                                                                                                                                  
def excel_safe(s: str) -> str:                                                                                                                    
    """Записывает управляющие символы так, как это делает сам Excel:                                                                              
    по стандарту OOXML они эскейпятся как _xHHDD_ и распаковываются                                                                               
    обратно в настоящий символ при чтении файла."""                                                                                               
    for i in range(0x20):                                                                                                                         
        if i in (9, 10, 13):                                                                                                                      
            continue                                                                                                                              
        s = s.replace(chr(i), "_x{:04X}_".format(i))                                                                                              
    return s                                                                                                                                      
                                                                                                                                                  
                                                                                                                                                  
                                                                                                                                                  
                                                                                                                                                  
def get_gtin(code):                                                                                                                               
    return code[2:16]                                                                                                                             
                                                                                                                                                  
def run():                                                                                                                                        
                                                                                                                                                  
        st.title(                                                                                                                                 
            "Сборка CSV файла для подачи отчета о нанесении с разделением в товарной группе РЭП"                                                  
        )                                                                                                                                         
        st.markdown(                                                                                                                              
            "ВНИМАНИЕ !!!! Все коды маркировки должны быть **полными — с криптохвостом**."                                                        
        )                                                                                                                                         
        # ---------- Выбор способа ввода ----------                                                                                               
        input_mode = st.radio(                                                                                                                    
            "Способ ввода данных:", ["📁 Из файла", "🔫 Со сканера"], horizontal=True                                                             
        )                                                                                                                                         
        inner_codes = []                                                                                                                          
        pack = None                                                                                                                               
        pack_gtin = None                                                                                                                          
        # ==================== РЕЖИМ 1: ФАЙЛЫ ====================                                                                                
        if input_mode == "📁 Из файла":                                                                                                           
            pack_file = st.file_uploader(                                                                                                         
                "Файл с кодом упаковки (txt) 📦", type="txt", key="pack"                                                                          
            )                                                                                                                                     
            inner_file = st.file_uploader(                                                                                                        
                "Файл с кодами вложений (txt) 🗃️🗃️🗃️🗃️🗃️", type="txt", key="inner"                                                                
            )                                                                                                                                     
            if pack_file:                                                                                                                         
                pack_lines = [                                                                                                                    
                    l.strip()                                                                                                                     
                    for l in pack_file.getvalue().decode("utf-8-sig").splitlines()                                                                
                    if l.strip()                                                                                                                  
                ]                                                                                                                                 
                if len(pack_lines) == 0:                                                                                                          
                    st.error("Файл с кодом упаковки пуст.")                                                                                       
                elif len(pack_lines) > 1:                                                                                                         
                    st.error(                                                                                                                     
                        "В файле с кодом упаковки несколько строк, а должен быть ровно один код."                                                 
                    )                                                                                                                             
                    with st.expander("Показать содержимое файла"):                                                                                
                        for l in pack_lines:                                                                                                      
                            st.code(l.replace(GS, "[GS]"), language=None)                                                                         
                else:                                                                                                                             
                    pack = correct_code(pack_lines[0])                                                                                            
                    st.caption(f"Код упаковки: {pack.replace(GS, '[GS]')}")                                                                       
            if inner_file:                                                                                                                        
                inner_codes = [                                                                                                                   
                    correct_code(l.strip())                                                                                                       
                    for l in inner_file.getvalue().decode("utf-8-sig").splitlines()                                                               
                    if l.strip()                                                                                                                  
                ]                                                                                                                                 
        # ==================== РЕЖИМ 2: СКАНЕР ====================                                                                               
        else:                                                                                                                                     
            if "inner_codes" not in st.session_state:                                                                                             
                st.session_state.inner_codes = []                                                                                                 
            if "scan_counter" not in st.session_state:                                                                                            
                st.session_state.scan_counter = 0                                                                                                 
            if "notice" not in st.session_state:                                                                                                  
                st.session_state.notice = None                                                                                                    
            st.subheader("1️ Код упаковки")                                                                                                        
            pack_code = st.text_input("Отсканируйте код упаковки", key="pack_code")                                                               
            if pack_code:                                                                                                                         
                st.caption(                                                                                                                       
                    f"Код упаковки: {pack_code.replace(GS, '[GS]')} (длина {len(pack_code)})"                                                     
                )                                                                                                                                 
            st.subheader(" 2️ Коды вложений")                                                                                                      
            new_code = st.text_input(                                                                                                             
                "Отсканируйте код вложения (Enter — добавить следующий)",                                                                         
                key=f"inner_scan_{st.session_state.scan_counter}",                                                                                
            )                                                                                                                                     
            if new_code:                                                                                                                          
                cleaned = new_code.strip()                                                                                                        
                if cleaned in st.session_state.inner_codes:                                                                                       
                    num = st.session_state.inner_codes.index(cleaned) + 1                                                                         
                    st.session_state.notice = (                                                                                                   
                        f"⚠️ Дубликат: этот код уже отсканирован "                                                                                
                        f"(он № {num} в списке). Код не добавлен."                                                                                
                    )                                                                                                                             
                else:                                                                                                                             
                    st.session_state.inner_codes.append(cleaned)                                                                                  
                    st.session_state.notice = None                                                                                                
                st.session_state.scan_counter += 1                                                                                                
                st.rerun()                                                                                                                        
            if st.session_state.notice:                                                                                                           
                st.warning(st.session_state.notice)                                                                                               
            if st.session_state.inner_codes:                                                                                                      
                st.write(f"Отсканировано вложений: **{len(st.session_state.inner_codes)}**")                                                      
                for i, c in enumerate(st.session_state.inner_codes):                                                                              
                    col1, col2 = st.columns([10, 1])                                                                                              
                    col1.caption(f"{i + 1}. {c.replace(GS, '[GS]')}")                                                                             
                    if col2.button("✖", key=f"del_{i}"):                                                                                         
                        st.session_state.inner_codes.pop(i)                                                                                       
                        st.rerun()                                                                                                                
                if st.button("🗑 Очистить все вложения"):                                                                                         
                    st.session_state.inner_codes = []                                                                                             
                    st.rerun()                                                                                                                    
            if pack_code:                                                                                                                         
                pack = correct_code(pack_code.strip())                                                                                            
                inner_codes = [correct_code(c) for c in st.session_state.inner_codes]                                                             
                                                                                                                                                  
                                                                                                                                                  
                                                                                                                                                  
                                                                                                                                                  
        # ==================== ОБЩИЕ ПРОВЕРКИ И СБОРКА ====================                                                                       
        if pack and inner_codes:                                                                                                                  
            # ---------- Проверка: код упаковки не должен попадать во вложения ----------                                                         
            if pack in inner_codes:                                                                                                               
                st.error(                                                                                                                         
                    "Код упаковки найден среди кодов вложений! "                                                                                  
                    "Уберите его из списка вложений или перепроверьте сканирование."                                                              
                )                                                                                                                                 
                if input_mode == "📁 Из файла":                                                                                                   
                    with st.expander("Показать проблемную строку в файле вложений"):                                                              
                        for l in inner_file.getvalue().decode("utf-8-sig").splitlines():                                                          
                            if correct_code(l.strip()) == pack:                                                                                   
                                st.code(l.replace(GS, "[GS]"), language=None)                                                                     
                st.stop()                                                                                                                         
            # ---------- Проверка: вложения должны быть уникальными ----------                                                                    
            seen, duplicates = set(), []                                                                                                          
            for c in inner_codes:                                                                                                                 
                if c in seen:                                                                                                                     
                    duplicates.append(c)                                                                                                          
                else:                                                                                                                             
                    seen.add(c)                                                                                                                   
            if duplicates:                                                                                                                        
                st.error(                                                                                                                         
                    f"Найдены дубликаты вложений: {len(duplicates)} шт. Каждый код должен встречаться один раз."                                  
                )                                                                                                                                 
                with st.expander("Показать дубликаты"):                                                                                           
                    for c in duplicates:                                                                                                          
                        st.code(c.replace(GS, "[GS]"), language=None)                                                                             
                st.stop()                                                                                                                         
            # Проверка длины: после correct_code все коды должны быть 92                                                                          
            bad_len = []                                                                                                                          
            if len(pack) != 92:                                                                                                                   
                bad_len.append(("код упаковки", pack))                                                                                            
            bad_len += [(f"№ {i + 1} вложение", c) for i, c in enumerate(inner_codes) if len(c) != 92]                                            
            if bad_len:                                                                                                                           
                st.error(                                                                                                                         
                    f"Проверка длины не пройдена: {len(bad_len)} код(ов) не по 92 символа."                                                       
                )                                                                                                                                 
                with st.expander("Показать проблемные коды"):                                                                                     
                    for label, c in bad_len:                                                                                                      
                        st.code(f"{label}, длина {len(c)}: {c}", language=None)                                                                   
                st.stop()                                                                                                                         
            # GS на позициях 38 и 45                                                                                                              
            wrong_gs = [("код упаковки", pack)] if (pack[38] != GS or pack[45] != GS) else []                                                     
            wrong_gs += [(f"№ {i + 1} вложение", c) for i, c in enumerate(inner_codes) if c[38] != GS or c[45] != GS]                             
                                                                                                                                                  
                                                                                                                                                  
            if wrong_gs:                                                                                                                          
                st.error(                                                                                                                         
                    f"У {len(wrong_gs)} кода(ов) символ GS не на позиции 38/45 — код повреждён или нестандартный."                                
                )                                                                                                                                 
                with st.expander("Показать проблемные коды"):                                                                                     
                    for c in wrong_gs:                                                                                                            
                        st.code(c, language=None)                                                                                                 
                st.stop()                                                                                                                         
            # GTIN упаковки = GTIN каждого вложения                                                                                               
            pack_gtin = get_gtin(pack)                                                                                                            
            st.write(f"GTIN упаковки: `{pack_gtin}`")                                                                                             
            mismatch = [(f"№ {i + 1}", c) for i, c in enumerate(inner_codes) if get_gtin(c) != pack_gtin]                                         
            if mismatch:                                                                                                                          
                st.error(                                                                                                                         
                    f"Проверка GTIN не пройдена: {len(mismatch)} вложений с другим GTIN. Ожидался `{pack_gtin}`."                                 
                )                                                                                                                                 
                with st.expander("Показать проблемные вложения"):                                                                                 
                    for label, c in mismatch:                                                                                                     
                        st.code(f"{label}, GTIN {get_gtin(c)}: {c.replace(GS, '[GS]')}", language=None)                                           
                st.stop()                                                                                                                         
            st.success(                                                                                                                           
                f"Все проверки пройдены: {len(inner_codes)} вложений совпадают с упаковкой."                                                      
            )                                                                                                                                     
                                                                                                                                                  
                                                                                                                                                  
            # ... (предыдущие проверки и логика остаются без изменений) ...                                                                       
                                                                                                                                                  
                                                                                                                                                  
            if st.button("🔗 Собрать CSV", type="primary"):                                                                                       
                st.session_state["csv_ready"] = True                                                                                              
            if st.session_state.get("csv_ready"):                                                                                                 
                # ---------- CSV для отчёта о нанесении ----------                                                                                
                buf = io.StringIO()                                                                                                               
                writer = csv.writer(buf)                                                                                                          
                for code in inner_codes:                                                                                                          
                    writer.writerow([code + GS + '301' + RS + pack])                                                                              
                st.download_button(                                                                                                               
                    label="⬇️ Скачать результат (CSV)",                                                                                            
                    data=buf.getvalue().encode("utf-8"),                                                                                          
                    file_name=f"razdelenie_{pack_gtin}.csv",                                                                                      
                    mime="text/csv",                                                                                                              
                )                                                                                                                                 
                st.divider()                                                                                                                      
                # ---------- Вопрос про GoLabel и Excel ----------                                                                                
                want_labels = st.radio(                                                                                                           
                    "🖨 Сформировать файл для печати наклеек в GoLabel?",                                                                         
                    ["Нет", "Да"],                                                                                                                
                    horizontal=True,                                                                                                              
                )                                                                                                                                 
                if want_labels == "Да":                                                                                                           
                    part_number = st.text_input(                                                                                                  
                        "Введите каталожный номер вложения",                                                                                      
                        key="part_number_input",                                                                                                  
                    )                                                                                                                             
                    if part_number:                                                                                                               
                        # Создаём DataFrame: Code — коды вложений, Partnumber — один номер на все                                                 
                        df_labels = pd.DataFrame(                                                                                                 
                            {                                                                                                                     
                                "Code": inner_codes,                                                                                              
                                "Partnumber": [part_number] * len(inner_codes),                                                                   
                            }                                                                                                                     
                        )                                                                                                                         
                        # Применяем excel_safe ко всем строкам — это убирает IllegalCharacterError                                                
                        out_view = df_labels.map(                                                                                                 
                            lambda x: excel_safe(x) if isinstance(x, str) else x                                                                  
                        )                                                                                                                         
                        buf = io.BytesIO()                                                                                                        
                        with pd.ExcelWriter(buf, engine="openpyxl") as writer:                                                                    
                            out_view.to_excel(writer, index=False)                                                                                
                        buf.seek(0)                                                                                                               
                        st.download_button(                                                                                                       
                            label="⬇️ Скачать Excel для GoLabel",                                                                                  
                            data=buf,                                                                                                             
                            file_name=f"nakleyki_{pack_gtin}.xlsx",                                                                               
                            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",                                             
                            type="primary",                                                                                                       
                        )                                                                                                                         