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

        def do_rollback(r):
            """Коллбэк отката: присваивание st.session_state['pack_code'] здесь легально,
            потому что коллбэк выполняется до создания виджетов на новом прогоне."""
            prev_pack = next(
                (p for p in st.session_state.packs if p.get("round") == r - 1), None
            )
            st.session_state.packs = [
                p for p in st.session_state.packs if p.get("round", 0) <= r - 1
            ]
            st.session_state.file_round = r - 1
            st.session_state.last_appended = r - 1
            st.session_state.pop(f"more_{r - 1}", None)
            st.session_state["csv_ready"] = False
            st.session_state.notice = None


            if prev_pack:
                st.session_state.inner_codes = list(prev_pack["inner"])
                # присваивание в коллбэке легально: выполняется до создания виджетов
                st.session_state[f"pack_code_{r - 1}"] = prev_pack["pack"]






            for k in [k for k in st.session_state.keys() if k.startswith("inner_scan_")]:
                st.session_state.pop(k)
            st.session_state.scan_counter = 0




        st.title(
            "Сборка CSV файла для подачи отчета о нанесении с разделением в товарной группе РЭП"
        )
        st.markdown(
            "ВНИМАНИЕ !!!! Все коды маркировки должны быть **полными — с криптохвостом**."
        )
        # ---------- Накопитель упаковок ----------
        if "packs" not in st.session_state:
            st.session_state.packs = []  # {"pack": код, "gtin": ..., "inner": [...], "round": r}
        if "file_round" not in st.session_state:
            st.session_state.file_round = 0
        if "last_appended" not in st.session_state:
            st.session_state.last_appended = -1
        r = st.session_state.file_round
        if st.session_state.packs:
            total_inner = sum(len(p["inner"]) for p in st.session_state.packs)
            st.info(
                f"📦 Уже собрано: упаковок — **{len(st.session_state.packs)}**, "
                f"вложений всего — **{total_inner}**."
            )


            # ---------- Кнопка отката: вернуться к предыдущей упаковке ----------
            if r > 0:
                st.button(
                    "◀️ Отменить последний шаг (вернуться к предыдущей упаковке)",
                    help="Введённые в текущем раунде данные будут потеряны",
                    on_click=do_rollback,
                    args=(r,),
                )


            # ---------- Панель удаления: доступна на любом шаге ----------
            with st.expander(
                "🗑 Накопленные упаковки и вложения (можно исправить на любом шаге)"
            ):
                for pi, p in enumerate(st.session_state.packs):
                    col_a, col_b = st.columns([10, 1])
                    col_a.markdown(
                        f"**Упаковка № {pi + 1}**"
                        f"вложений: **{len(p['inner'])}**"
                    )
                    col_a.caption(f"Код упаковки: {p['pack'].replace(GS, '[GS]')}")
                    if col_b.button("✖", key=f"del_pack_{pi}", help="Удалить упаковку целиком"):
                        # если удаляем упаковку, добавленную в текущем раунде —
                        # сбрасываем флаг, чтобы её можно было ввести заново
                        if p.get("round") == r:
                            st.session_state.last_appended = -1
                        st.session_state.packs.pop(pi)
                        st.rerun()
                    for ci, c in enumerate(p["inner"]):
                        ccol1, ccol2 = st.columns([10, 1])
                        ccol1.caption(f"№ {ci + 1}. {c.replace(GS, '[GS]')}")
                        if ccol2.button("✖", key=f"del_c_{pi}_{ci}", help="Удалить этот код"):
                            p["inner"].pop(ci)
                            if p.get("round") == r:
                                st.session_state.last_appended = -1
                            st.rerun()
                    if not p["inner"]:
                        st.warning(
                            f"В упаковке № {pi + 1} не осталось вложений — "
                            "она не попадёт в CSV. Удалите её или досканируйте вложения."
                        )
                    st.divider()


        # ---------- Выбор способа ввода ----------


        # ключ без номера раунда: выбор способа ввода сохраняется
        # между раундами и при откате
        input_mode = st.radio(
            "Способ ввода данных:",
            ["📁 Из файла", "🔫 Со сканера"],
            horizontal=True,
            key="input_mode",
        )






        inner_codes = []
        pack = None
        pack_gtin = None
        # ==================== РЕЖИМ 1: ФАЙЛЫ ====================
        if input_mode == "📁 Из файла":
            pack_file = st.file_uploader(
                "Файл с кодом упаковки (txt) 📦", type="txt", key=f"pack_{r}"
            )
            inner_file = st.file_uploader(
                "Файл с кодами вложений (txt) 🗃️🗃️🗃️🗃️🗃️", type="txt", key=f"inner_{r}"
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
            pack_code = st.text_input("Отсканируйте код упаковки", key=f"pack_code_{r}")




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
                    if col2.button("✖", key=f"del_{i}_{r}"):
                        st.session_state.inner_codes.pop(i)
                        st.rerun()
                if st.button("🗑 Очистить все вложения"):
                    st.session_state.inner_codes = []
                    st.rerun()
            if pack_code:
                pack = correct_code(pack_code.strip())
                inner_codes = [correct_code(c) for c in st.session_state.inner_codes]
        # ==================== ОБЩИЕ ПРОВЕРКИ И СБОРКА ====================
        # раунд уже завершён? (например, вернулись кнопкой отката —
        # тогда загрузчики пустые, но упаковка уже лежит в накопителе)
        round_pack = next(
            (p for p in st.session_state.packs if p.get("round") == r), None
        )


        if (pack and inner_codes) or round_pack:
            if not round_pack:
                # ---------- Обычный путь: все проверки как были ----------
                # Проверка: код упаковки не должен попадать во вложения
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
                # Проверка: вложения должны быть уникальными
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
                bad_len += [
                    (f"№ {i + 1} вложение", c)
                    for i, c in enumerate(inner_codes)
                    if len(c) != 92
                ]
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
                wrong_gs += [
                    (f"№ {i + 1} вложение", c)
                    for i, c in enumerate(inner_codes)
                    if c[38] != GS or c[45] != GS
                ]
                if wrong_gs:
                    st.error(
                        f"У {len(wrong_gs)} кода(ов) символ GS не на позиции 38/45 — код повреждён или нестандартный."
                    )
                    with st.expander("Показать проблемные коды"):
                        for label, c in wrong_gs:
                            st.code(f"{label}: {c.replace(GS, '[GS]')}", language=None)
                    st.stop()
                # GTIN упаковки = GTIN каждого вложения
                pack_gtin = get_gtin(pack)
                st.write(f"GTIN упаковки: `{pack_gtin}`")
                mismatch = [
                    (f"№ {i + 1}", c)
                    for i, c in enumerate(inner_codes)
                    if get_gtin(c) != pack_gtin
                ]
                if mismatch:
                    st.error(
                        f"Проверка GTIN не пройдена: {len(mismatch)} вложений с другим GTIN. Ожидался `{pack_gtin}`."
                    )
                    with st.expander("Показать проблемные вложения"):
                        for label, c in mismatch:
                            st.code(
                                f"{label}, GTIN {get_gtin(c)}: {c.replace(GS, '[GS]')}",
                                language=None,
                            )
                    st.stop()
                # Проверка на пересечение с уже накопленными упаковками
                # сравниваем только с упаковками из ПРЕДЫДУЩИХ раундов,
                # иначе текущая упаковка найдёт саму себя как дубликат
                prev_packs = [p for p in st.session_state.packs if p.get("round") != r]
                prev_inner_all = [c for p in prev_packs for c in p["inner"]]
                prev_pack_codes = [p["pack"] for p in prev_packs]
                if pack in prev_pack_codes:
                    st.error(
                        "Эта упаковка уже была введена ранее! "
                        "Одну и ту же упаковку нельзя разделить дважды. "
                        "Удалите её из накопителя (панель «Накопленные упаковки и вложения» выше) "
                        "или введите другую упаковку."
                    )
                    st.stop()
                dup_inner = []
                for i, c in enumerate(inner_codes):
                    if c in prev_inner_all:
                        for p in prev_packs:
                            if c in p["inner"]:
                                dup_inner.append(
                                    (
                                        i + 1,
                                        f"уже есть в упаковке (GTIN {p['gtin']}, № {p['inner'].index(c) + 1})",
                                    )
                                )
                                break
                if dup_inner:
                    st.error(
                        f"Один и тот же код вложения попал в разные упаковки: {len(dup_inner)} шт. "
                        "Код маркировки может принадлежать только одной упаковке."
                    )
                    with st.expander("Показать проблемные вложения"):
                        for num, reason in dup_inner:
                            st.code(f"№ {num} (текущая упаковка): {reason}", language=None)
                    st.stop()
                st.success(
                    f"Все проверки пройдены: {len(inner_codes)} вложений совпадают с упаковкой."
                )
                # ---------- Добавляем упаковку в накопитель (один раз за раунд) ----------
                if st.session_state.last_appended != r:
                    st.session_state.packs.append(
                        {"pack": pack, "gtin": pack_gtin, "inner": inner_codes, "round": r}
                    )
                    st.session_state.last_appended = r
            else:
                # ---------- Раунд уже завершён: итог без повторных проверок ----------
                pack_gtin = round_pack["gtin"]
                st.success(
                    f"Упаковка этого раунда уже введена: GTIN `{pack_gtin}`, "
                    f"вложений — {len(round_pack['inner'])}. "
                    "Если нужно её исправить — удалите в панели выше и введите заново."
                )


            st.divider()
            # ---------- Вопрос: разделить ещё одну упаковку? ----------
            # index=None — в начале ничего не выбрано, пока пользователь не ответит,
            # кнопка CSV не появляется
            more = st.radio(
                "Хотите ли разделить ещё одну упаковку?",
                ["Да", "Нет"],
                horizontal=True,
                key=f"more_{r}",
                index=None,
            )
            if more == "Да":
                # запускаем новый раунд ввода: чистим состояние, сбрасываем загрузчики
                st.session_state.file_round += 1
                st.session_state.last_appended = -1
                st.session_state["csv_ready"] = False
                if "inner_codes" in st.session_state:
                    st.session_state.inner_codes = []
                st.session_state.notice = None


                # поле упаковки привязано к раунду (pack_code_{r}) и в новом
                # раунде создаётся пустым — чистить его не нужно

                # чистим поля ввода сканера, чтобы последнее отсканированное
                # вложение не добавилось заново в новом раунде
                for k in [k for k in st.session_state.keys() if k.startswith("inner_scan_")]:
                    st.session_state.pop(k)
                st.rerun()
            elif more == "Нет":
                # ==================== СБОРКА CSV ПО ВСЕМ УПАКОВКАМ ====================
                if st.button("🔗 Сформировать CSV", type="primary"):
                    st.session_state["csv_ready"] = True
                if st.session_state.get("csv_ready"):
                    buf = io.StringIO()
                    writer = csv.writer(buf)
                    for p in st.session_state.packs:
                        for code in p["inner"]:
                            writer.writerow([code + GS + "301" + RS + p["pack"]])
                    st.download_button(
                        label="⬇️ Скачать результат (CSV)",
                        data=buf.getvalue().encode("utf-8"),
                        file_name="razdelenie.csv",
                        mime="text/csv",
                    )
                    st.divider()
                    # ---------- Вопрос про GoLabel и Excel (по всем упаковкам) ----------
                    all_inner = [c for p in st.session_state.packs for c in p["inner"]]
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
                            df_labels = pd.DataFrame(
                                {
                                    "Code": all_inner,
                                    "Partnumber": [part_number] * len(all_inner),
                                }
                            )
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
                                file_name="nakleyki.xlsx",
                                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                type="primary",
                            )