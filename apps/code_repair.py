import io
import streamlit as st
import pandas as pd
import openpyxl


def correct_code(code: str) -> str:
    """Чинит код, повреждённый при передаче СУЗ -> 1С:
    текстовый '\x1d' заменяется на настоящий GS-разделитель."""
    gs = "\x1d"
    res = code.replace("\\x1d", gs)
    # страховка: иногда разделитель приходит в юникод-записи
    res = res.replace("\\u001d", gs)
    return res


def excel_safe(s: str) -> str:
    """Записывает управляющие символы так, как это делает сам Excel:
    по стандарту OOXML они эскейпятся как _xHHDD_ и распаковываются
    обратно в настоящий символ при чтении файла."""
    for i in range(0x20):
        if i in (
            9,
            10,
            13,
        ):  # табуляция, перевод строки, возврат каретки — валидны в XML
            continue
        s = s.replace(chr(i), "_x{:04X}_".format(i))
    return s

def run():
        st.title(" 🛠️ Ремонт кодов маркировки СУЗ → 1С")
        st.caption("**Чинит коды, повреждённые при передаче КМ из  СУЗ → 1С: "
                   "текстовый '\\x1d' заменяется на настоящий GS-разделитель.**")
        st.markdown("Загрузите Excel файл: **1-й столбец** — коды маркировки, ")
        st.markdown("**2-й столбец** — каталожные номера. ")
        st.markdown("Первая строка — заголовок.")
        
        file = st.file_uploader("Файл Excel 📊", type=["xlsx", "xls", "xlsm"])
        if file:
            df = pd.read_excel(file, header=0, dtype=str).fillna("")
            df = df.apply(lambda col: col.map(lambda x: x.strip() if isinstance(x, str) else x))
            if df.shape[1] < 2:
                st.error(
                    "Нужен файл минимум с двумя столбцами: код маркировки и каталожный номер."
                )
                st.stop()
            result = df.copy()
            result.iloc[:, 0] = result.iloc[:, 0].map(lambda x: correct_code(x) if x else x)
            fixed_count = sum(1 for a, b in zip(df.iloc[:, 0], result.iloc[:, 0]) if a != b)
            st.success(f"Обработано строк: {len(df)}. Исправлено кодов: **{fixed_count}**.")
            # Записываем xlsx: GS в ячейках эскейпится как в настоящем Excel,
            # приложение печати получит настоящий символ GS
            out_view = result.map(lambda x: excel_safe(x) if isinstance(x, str) else x)
            buf = io.BytesIO()
            with pd.ExcelWriter(buf, engine="openpyxl") as writer:
                out_view.to_excel(writer, index=False)
            buf.seek(0)
            st.download_button(
                label="⬇️ Скачать исправленный файл (Excel)",
                data=buf,
                file_name="codes_fixed.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                type="primary",
            )
        