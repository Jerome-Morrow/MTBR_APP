import streamlit as st
import os


st.set_page_config(
    page_title="МТБР apps",
    layout="wide",
    initial_sidebar_state="collapsed"
)


# Стили для больших кнопок
st.markdown("""
<style>
    .big-button {
        display: block;
        width: 100%;
        padding: 100px 80px;
        font-size: 24px;
        font-weight: 600;
        border-radius: 16px;
        text-align: center;
        background-color: var(--st-primary-color);
        color: white;
        border: none;
        cursor: pointer;
        box-shadow: 0 4px 12px rgba(0,0,0,0.15);
        transition: transform 0.15s, box-shadow 0.15s;
    }
    .big-button:hover {
        transform: translateY(-2px);
        box-shadow: 0 6px 16px rgba(0,0,0,0.2);
    }
</style>
""", unsafe_allow_html=True)


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
img_path = os.path.join(BASE_DIR, "logo.png")


# --- ГЛАВНЫЙ ЗАГОЛОВОК (самый первый и крупный) ---
col_img, col_txt = st.columns([1, 8])  # картинка слева, заголовок справа


with col_img:
    if os.path.exists(img_path):
        st.image(img_path, width=150)
    else:
        st.markdown("<div style='font-size:150px; line-height:1.2;'>🚀</div>", unsafe_allow_html=True)


with col_txt:
    st.markdown("# Панель мини-приложений")
    st.subheader("Выберите инструмент для работы")


# --- Первый ряд кнопок: [отступ, кнопка 1, кнопка 2, кнопка 3, кнопка 4, отступ] ---
col1, col2, col3, col4, col5, col6 = st.columns([1, 2, 2, 2, 2, 1])


with col2:
    if st.button("🔢 Калькулятор доставки", key="btn_calc", use_container_width=True):
        st.session_state["app"] = "calc_delivery"
        st.rerun()


with col3:
    if st.button("📦 Обработка тендера Сельта", key="btn_inv", use_container_width=True):
        st.session_state["app"] = "inventory_check"
        st.rerun()


with col4:
    if st.button("🧾 Генерация заказ-нарядов WB", key="btn_order_pdf", use_container_width=True):
        st.session_state["app"] = "order_pdf"
        st.rerun()


with col5:
    if st.button("✂️ Разделение упаковки РЭП", key="btn_repack", use_container_width=True):
        st.session_state["app"] = "marking_separation"
        st.session_state.pop("inner_codes", None)
        st.session_state.pop("scan_counter", None)
        st.session_state.pop("notice", None)
        st.session_state.pop("pack_code", None)
        st.rerun()


# --- Второй ряд: новая кнопка под первой ---
row2_empty1, row2_btn, row2_empty2 = st.columns([1, 2, 5])

with row2_btn:
    if st.button("🛠️ Ремонт кодов СУЗ → 1С", key="btn_code_repair", use_container_width=True):
        st.session_state["app"] = "code_repair"
        st.rerun()


current_app = st.session_state.get("app")


if current_app == "calc_delivery":
    from apps.delivery_calc import run
    run()
elif current_app == "inventory_check":
    from apps.making_selta_orders import run
    run()
elif current_app == "order_pdf":
    from apps.order_pdf_generator import run
    run()
elif current_app == "marking_separation":
    from apps.marking_separation import run
    run()
elif current_app == "code_repair":
    from apps.code_repair import run
    run()
else:
    st.info("Нажмите на кнопку, чтобы запустить приложение.")
