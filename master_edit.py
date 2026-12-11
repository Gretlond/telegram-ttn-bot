# =============================================================
# РЕДАКТИРОВАНИЕ ЗАЯВКИ МАСТЕРОМ
# =============================================================
from telebot import types
from datetime import datetime, timedelta

from config import bot, user_data, master_edit_state, YOUR_TELEGRAM_ID
from utils import (safe_edit_message_text, parse_order_index,
                   number_to_text, is_valid_waybill_number)
from pricing import uses_quantity_for_cost, refresh_cargo_cost
from keyboards import get_main_keyboard
from database import (UNITS, CARS, CARGO_TYPES, CARGO_DISTANCES,
                      PLATFORM_CATEGORIES, PLATFORM_CARGOS,
                      subcategory_name, subcategory_has_distance)
from master_menu import show_master_menu, rebuild_word_from_order
import orders_db

from log_setup import get_logger

logger = get_logger(__name__)

# =============================================================
# /CANCEL
# =============================================================
@bot.message_handler(commands=['cancel'])
def cancel_any_input(message):
    user_id = message.chat.id
    if user_data.get(user_id, {}).get('reg_driver'):
        user_data[user_id].pop('reg_driver', None)
        bot.send_message(user_id, "❌ Регистрация отменена.",
                         reply_markup=get_main_keyboard())
        return

    if master_edit_state.get(user_id, {}).get('action') == 'manual_reg':
        master_edit_state.pop(user_id, None)
        bot.send_message(user_id, "❌ Отменено.")
        from registry import render_current_registry
        render_current_registry(user_id)
        return

    state = master_edit_state.pop(user_id, None)
    if state:
        order_id = state.get('order_id')
        bot.send_message(user_id, "❌ Действие отменено.")
        if order_id:
            show_master_edit_menu(user_id, order_id)
        else:
            show_master_menu(user_id)
    else:
        bot.send_message(user_id, "Нечего отменять.", reply_markup=get_main_keyboard())

# =============================================================
# МЕНЮ РЕДАКТИРОВАНИЯ
# =============================================================
def show_master_edit_menu(user_id, order_id, message_id=None):
    order = orders_db.get_order(order_id)
    if not order: return
    text = (f"✏️ *Редактирование заявки №{order_id}*\n\n"
            f"📄 Путевой: {order['waybill_number']}\n📅 Дата: {order['date']}\n"
            f"🚛 {order['car_model']} ({order['car_plate']})\n🚚 Прицеп: {order['trailer_info']}\n"
            f"📍 {order['loading_point']} → {order['unloading_point']}\n\nВыберите действие:")
    m = types.InlineKeyboardMarkup(row_width=1)
    m.add(types.InlineKeyboardButton("📝 Изменить существующие данные",
                                     callback_data=f"medit_existing_{order_id}"))
    m.add(types.InlineKeyboardButton("📦 Редактировать грузы",
                                     callback_data=f"medit_cargos_{order_id}"))
    m.add(types.InlineKeyboardButton("➕ Добавить недостающие данные",
                                     callback_data=f"medit_add_{order_id}"))
    m.add(types.InlineKeyboardButton("💰 Рассчитать стоимость",
                                     callback_data=f"medit_calc_{order_id}"))
    m.add(types.InlineKeyboardButton("⬅️ К заявке", callback_data=f"view_order_{order_id}"))
    safe_edit_message_text(chat_id=user_id, message_id=message_id, text=text,
                           parse_mode='Markdown', reply_markup=m)


def show_edit_existing_menu(user_id, order_id, message_id=None):
    order = orders_db.get_order(order_id)
    if not order: return
    text = (f"📝 *Изменить существующие данные*\n\n"
            f"📄 Путевой: {order['waybill_number']}\n📅 Дата: {order['date']}\n"
            f"🚛 {order['car_model']} ({order['car_plate']})\n🚚 Прицеп: {order['trailer_info']}\n"
            f"📍 {order['loading_point']} → {order['unloading_point']}\n\nЧто изменить?")
    m = types.InlineKeyboardMarkup(row_width=2)
    m.add(types.InlineKeyboardButton("📄 Путевой", callback_data=f"medit_field_{order_id}_waybill"),
          types.InlineKeyboardButton("📅 Дата", callback_data=f"medit_field_{order_id}_date"))
    m.add(types.InlineKeyboardButton("🚚 Прицеп", callback_data=f"medit_field_{order_id}_trailer"),
          types.InlineKeyboardButton("🔢 Машина", callback_data=f"medit_field_{order_id}_car"))
    m.add(types.InlineKeyboardButton("📍 Погрузка", callback_data=f"medit_field_{order_id}_loading"),
          types.InlineKeyboardButton("🏁 Разгрузка", callback_data=f"medit_field_{order_id}_unloading"))
    m.add(types.InlineKeyboardButton("👤 Водитель", callback_data=f"medit_field_{order_id}_driver"),
          types.InlineKeyboardButton("📦 Грузы", callback_data=f"medit_cargos_{order_id}"))
    m.add(types.InlineKeyboardButton("⬅️ Назад", callback_data=f"medit_{order_id}"))
    safe_edit_message_text(chat_id=user_id, message_id=message_id, text=text,
                           parse_mode='Markdown', reply_markup=m)


def show_add_data_menu(user_id, order_id, message_id=None):
    order = orders_db.get_order(order_id)
    if not order: return
    cargos = orders_db.get_cargos(order_id)
    text = "➕ *Добавить недостающие данные*\n\nВыберите груз:\n"
    for i, c in enumerate(cargos, 1):
        text += (f"\n*{i}.* {c.get('cargo_name', '')[:30]}\n"
                 f"   Количество: {c.get('quantity', '') or '—'} | "
                 f"Мест: {c.get('places', '') or '—'}\n")
    m = types.InlineKeyboardMarkup(row_width=1)
    for i, c in enumerate(cargos):
        m.add(types.InlineKeyboardButton(f"📦 {i+1}. {c.get('cargo_name', '')[:25]}",
                                         callback_data=f"medit_addcargo_{order_id}_{i}"))
    m.add(types.InlineKeyboardButton("⬅️ Назад", callback_data=f"medit_{order_id}"))
    safe_edit_message_text(chat_id=user_id, message_id=message_id, text=text,
                           parse_mode='Markdown', reply_markup=m)


def show_add_cargo_menu(user_id, order_id, index, message_id=None):
    cargos = orders_db.get_cargos(order_id)
    if index < 0 or index >= len(cargos): return
    c = cargos[index]
    text = (f"📦 *Груз {index+1}*\n\nНазвание: {c.get('cargo_name', '-')}\n"
            f"Масса: {c.get('cargo_qty', '-')}\n🔢 Количество: {c.get('quantity', '—')}\n"
            f"📦 Мест: {c.get('places', '—')}\n\nЧто добавить?")
    m = types.InlineKeyboardMarkup(row_width=1)
    m.add(types.InlineKeyboardButton("🔢 Задать количество",
                                     callback_data=f"medit_set_qty_{order_id}_{index}"))
    m.add(types.InlineKeyboardButton("⚖️ Количество = массе",
                                     callback_data=f"medit_equal_{order_id}_{index}"))
    m.add(types.InlineKeyboardButton("📦 Количество мест",
                                     callback_data=f"medit_places_{order_id}_{index}"))
    m.add(types.InlineKeyboardButton("⬅️ Назад", callback_data=f"medit_add_{order_id}"))
    safe_edit_message_text(chat_id=user_id, message_id=message_id, text=text,
                           parse_mode='Markdown', reply_markup=m)


# =============================================================
# РЕДАКТИРОВАНИЕ ГРУЗОВ ЗАЯВКИ
# =============================================================
def _cancel_cargo_edit(user_id, state):
    bot.send_message(user_id, "❌ Отменено.")
    if state and state.get('order_id'):
        show_master_edit_menu(user_id, state['order_id'])


def _save_master_cargos(user_id, order_id, cargos):
    orders_db.save_cargos(order_id, cargos, actor_id=user_id)
    orders_db.recalculate_order_totals(order_id)
    try:
        merged = rebuild_word_from_order(order_id)
        if merged:
            bot.send_message(user_id, "✅ Изменения сохранены. Документ пересоздан:")
            with open(merged, 'rb') as f:
                bot.send_document(user_id, f, caption=f"📄 Заявка №{order_id}")
    except Exception as e:
        logger.exception(f"Ошибка Word: {e}")
        bot.send_message(user_id, f"⚠️ Изменения сохранены, но Word не пересоздан: {e}")


def show_master_cargos_menu(user_id, order_id, message_id=None):
    order = orders_db.get_order(order_id)
    if not order:
        return
    cargos = orders_db.get_cargos(order_id)
    text = f"📦 *Грузы заявки №{order_id}*\n\n"
    if not cargos:
        text += "_Грузов нет._\n"
    for i, c in enumerate(cargos, 1):
        qd = c.get('quantity') or c.get('cargo_qty') or '—'
        text += (f"*{i}.* {c.get('cargo_name', '—')}\n"
                 f"   {qd} {c.get('unit', '')} • масса {c.get('cargo_qty', '—')} • "
                 f"мест {c.get('places', '—')}\n")
    m = types.InlineKeyboardMarkup(row_width=1)
    for i, c in enumerate(cargos):
        m.add(types.InlineKeyboardButton(
            f"📦 {i + 1}. {c.get('cargo_name', '')[:30]}",
            callback_data=f"medit_cargo_{order_id}_{i}"))
    m.add(types.InlineKeyboardButton("⬅️ Назад", callback_data=f"medit_{order_id}"))
    if message_id:
        safe_edit_message_text(chat_id=user_id, message_id=message_id,
                               text=text, parse_mode='Markdown', reply_markup=m)
    else:
        bot.send_message(user_id, text, parse_mode='Markdown', reply_markup=m)


def show_master_cargo_card(user_id, order_id, index, message_id=None):
    cargos = orders_db.get_cargos(order_id)
    if index < 0 or index >= len(cargos):
        return
    c = cargos[index]
    text = (f"📦 *Груз {index + 1}*\n\n"
            f"Название: {c.get('cargo_name', '—')}\n"
            f"Ед. изм.: {c.get('unit', '—')}\n"
            f"Количество: {c.get('quantity', c.get('cargo_qty', '—'))}\n"
            f"Масса: {c.get('cargo_qty', '—')}\n"
            f"Рейсы: {c.get('trips', '—')}\n"
            f"Мест: {c.get('places', '—')}\n"
            f"Цена: {c.get('price', '—')}\n"
            f"НДС: {c.get('vat_rate', '—')}\n\nЧто изменить?")
    m = types.InlineKeyboardMarkup(row_width=2)
    m.add(types.InlineKeyboardButton("📝 Название",
                                     callback_data=f"medit_cargo_name_{order_id}_{index}"),
          types.InlineKeyboardButton("📏 Ед. изм.",
                                     callback_data=f"medit_cargo_unit_{order_id}_{index}"))
    m.add(types.InlineKeyboardButton("🔢 Количество",
                                     callback_data=f"medit_cargo_qty_{order_id}_{index}"),
          types.InlineKeyboardButton("⚖️ Масса",
                                     callback_data=f"medit_cargo_mass_{order_id}_{index}"))
    m.add(types.InlineKeyboardButton("🔁 Рейсы",
                                     callback_data=f"medit_cargo_trips_{order_id}_{index}"),
          types.InlineKeyboardButton("📦 Места",
                                     callback_data=f"medit_cargo_places_{order_id}_{index}"))
    m.add(types.InlineKeyboardButton("💰 Цена/НДС",
                                     callback_data=f"calc_cargo_{order_id}_{index}"))
    m.add(types.InlineKeyboardButton("🗑 Удалить груз",
                                     callback_data=f"medit_cargo_del_{order_id}_{index}"))
    m.add(types.InlineKeyboardButton("⬅️ К грузам",
                                     callback_data=f"medit_cargos_{order_id}"))
    if message_id:
        safe_edit_message_text(chat_id=user_id, message_id=message_id,
                               text=text, parse_mode='Markdown', reply_markup=m)
    else:
        bot.send_message(user_id, text, parse_mode='Markdown', reply_markup=m)


@bot.callback_query_handler(func=lambda c: c.data.startswith('medit_cargos_'))
def medit_cargos_router(call):
    show_master_cargos_menu(call.message.chat.id,
                            int(call.data.replace('medit_cargos_', '')),
                            call.message.message_id)


@bot.callback_query_handler(func=lambda c: (
    c.data.startswith('medit_cargo_')
    and not c.data.startswith((
        'medit_cargo_name_', 'medit_cargo_unit_', 'medit_cargo_qty_',
        'medit_cargo_mass_', 'medit_cargo_trips_', 'medit_cargo_places_',
        'medit_cargo_del_',
    ))
))
def medit_cargo_card_router(call):
    rest = call.data.replace('medit_cargo_', '')
    order_id, index = parse_order_index(rest)
    if order_id is None:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    show_master_cargo_card(call.message.chat.id, order_id, index,
                           call.message.message_id)


def _order_car_type(order):
    plate = (order.get('car_plate') or '').strip()
    for car in CARS.values():
        if (car.get('plate') or '').strip() == plate:
            return car.get('type', 'tipper')
    return 'tipper'


def _cname_parts(data, prefix):
    rest = data[len(prefix):]
    order_part, _, tail = rest.partition('::')
    order_id, index = parse_order_index(order_part)
    return order_id, index, tail


def _cname_type_menu(order_id, index):
    m = types.InlineKeyboardMarkup(row_width=1)
    for cargo_id, info in CARGO_TYPES.items():
        m.add(types.InlineKeyboardButton(
            info.get('name', '—'),
            callback_data=f"medit_cname_type_{order_id}_{index}::{cargo_id}"))
    m.add(types.InlineKeyboardButton(
        "✏️ Ввести вручную",
        callback_data=f"medit_cname_manual_{order_id}_{index}"))
    m.add(types.InlineKeyboardButton(
        "⬅️ Назад", callback_data=f"medit_cargo_{order_id}_{index}"))
    return m


def _show_cname_picker(user_id, order_id, index, message_id=None):
    order = orders_db.get_order(order_id)
    if not order:
        return
    cargos = orders_db.get_cargos(order_id)
    current = (cargos[index].get('cargo_name', '—')
               if 0 <= index < len(cargos) else '—')
    if _order_car_type(order) == 'platform':
        m = types.InlineKeyboardMarkup(row_width=1)
        for cat_id, cat in PLATFORM_CATEGORIES.items():
            m.add(types.InlineKeyboardButton(
                f"{cat.get('icon', '📦')} {cat.get('name', '')}",
                callback_data=f"medit_cname_pcat_{order_id}_{index}::{cat_id}"))
        m.add(types.InlineKeyboardButton(
            "✏️ Ввести вручную",
            callback_data=f"medit_cname_manual_{order_id}_{index}"))
        m.add(types.InlineKeyboardButton(
            "⬅️ Назад", callback_data=f"medit_cargo_{order_id}_{index}"))
        text = (f"📦 *Замена груза*\n\nСейчас: {current}\n\n"
                f"Выберите категорию:")
    else:
        m = _cname_type_menu(order_id, index)
        text = (f"📦 *Замена груза*\n\nСейчас: {current}\n\n"
                f"Выберите тип груза:")
    if message_id:
        safe_edit_message_text(chat_id=user_id, message_id=message_id,
                               text=text, parse_mode='Markdown', reply_markup=m)
    else:
        bot.send_message(user_id, text, parse_mode='Markdown', reply_markup=m)


def _show_cname_sub(user_id, order_id, index, cargo_id, message_id=None):
    info = CARGO_TYPES.get(cargo_id, {})
    m = types.InlineKeyboardMarkup(row_width=1)
    for sub_id, sub_value in (info.get('subcategories') or {}).items():
        m.add(types.InlineKeyboardButton(
            subcategory_name(sub_value),
            callback_data=f"medit_cname_sub_{order_id}_{index}::{cargo_id}::{sub_id}"))
    m.add(types.InlineKeyboardButton(
        "⬅️ Назад", callback_data=f"medit_cargo_name_{order_id}_{index}"))
    text = f"📦 *{info.get('name', '')}*\n\nВыберите категорию:"
    if message_id:
        safe_edit_message_text(chat_id=user_id, message_id=message_id,
                               text=text, parse_mode='Markdown', reply_markup=m)
    else:
        bot.send_message(user_id, text, parse_mode='Markdown', reply_markup=m)


def _show_cname_dist(user_id, order_id, index, base_name, message_id=None):
    master_edit_state[user_id] = {
        'action': 'cname_pick', 'order_id': order_id,
        'cargo_index': index, 'base_name': base_name,
    }
    m = types.InlineKeyboardMarkup(row_width=1)
    for dist_id, dist_text in CARGO_DISTANCES.items():
        m.add(types.InlineKeyboardButton(
            dist_text,
            callback_data=f"medit_cname_dist_{order_id}_{index}::{dist_id}"))
    m.add(types.InlineKeyboardButton(
        "Без расстояния",
        callback_data=f"medit_cname_dist_{order_id}_{index}::none"))
    m.add(types.InlineKeyboardButton(
        "⬅️ Назад", callback_data=f"medit_cargo_name_{order_id}_{index}"))
    text = f"📦 *{base_name}*\n\nВыберите расстояние:"
    if message_id:
        safe_edit_message_text(chat_id=user_id, message_id=message_id,
                               text=text, parse_mode='Markdown', reply_markup=m)
    else:
        bot.send_message(user_id, text, parse_mode='Markdown', reply_markup=m)


def _set_cname(user_id, order_id, index, name):
    cargos = orders_db.get_cargos(order_id)
    if index < 0 or index >= len(cargos):
        return
    cargos[index]['cargo_name'] = name
    master_edit_state.pop(user_id, None)
    _save_master_cargos(user_id, order_id, cargos)
    show_master_cargo_card(user_id, order_id, index)


@bot.callback_query_handler(func=lambda c: c.data.startswith('medit_cargo_name_'))
def medit_cargo_name_router(call):
    order_id, index = parse_order_index(
        call.data.replace('medit_cargo_name_', ''))
    if order_id is None:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    bot.answer_callback_query(call.id)
    _show_cname_picker(call.message.chat.id, order_id, index,
                       call.message.message_id)


@bot.callback_query_handler(func=lambda c: c.data.startswith('medit_cname_manual_'))
def medit_cname_manual(call):
    order_id, index = parse_order_index(
        call.data.replace('medit_cname_manual_', ''))
    if order_id is None:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    user_id = call.message.chat.id
    master_edit_state[user_id] = {'order_id': order_id,
                                  'cargo_index': index,
                                  'action': 'cargo_name'}
    back = types.InlineKeyboardMarkup(row_width=1)
    back.add(types.InlineKeyboardButton(
        "⬅️ Назад", callback_data=f"medit_cargo_name_{order_id}_{index}"))
    safe_edit_message_text(chat_id=user_id, message_id=call.message.message_id,
                           text="📝 Введите новое название груза:\n\n_Отмена: /cancel_",
                           parse_mode='Markdown', reply_markup=back)
    bot.register_next_step_handler_by_chat_id(user_id, save_master_cargo_name)


@bot.callback_query_handler(func=lambda c: c.data.startswith('medit_cname_type_'))
def medit_cname_type(call):
    order_id, index, cargo_id = _cname_parts(
        call.data, 'medit_cname_type_')
    if order_id is None:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    info = CARGO_TYPES.get(cargo_id)
    if not info:
        bot.answer_callback_query(call.id, "Груз не найден."); return
    user_id = call.message.chat.id
    if info.get('subcategories'):
        _show_cname_sub(user_id, order_id, index, cargo_id,
                        call.message.message_id)
    elif info.get('has_distance'):
        _show_cname_dist(user_id, order_id, index,
                         info.get('name', ''), call.message.message_id)
    else:
        _set_cname(user_id, order_id, index, info.get('name', ''))


@bot.callback_query_handler(func=lambda c: c.data.startswith('medit_cname_sub_'))
def medit_cname_sub(call):
    order_id, index, tail = _cname_parts(call.data, 'medit_cname_sub_')
    if order_id is None or '::' not in tail:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    cargo_id, sub_id = tail.split('::', 1)
    info = CARGO_TYPES.get(cargo_id, {})
    sub_value = (info.get('subcategories') or {}).get(sub_id)
    if sub_value is None:
        bot.answer_callback_query(call.id, "Груз не найден."); return
    user_id = call.message.chat.id
    base_name = subcategory_name(sub_value)
    if subcategory_has_distance(info, sub_value):
        _show_cname_dist(user_id, order_id, index, base_name,
                         call.message.message_id)
    else:
        _set_cname(user_id, order_id, index, base_name)


@bot.callback_query_handler(func=lambda c: c.data.startswith('medit_cname_dist_'))
def medit_cname_dist(call):
    order_id, index, dist_id = _cname_parts(call.data, 'medit_cname_dist_')
    user_id = call.message.chat.id
    state = master_edit_state.get(user_id, {})
    base_name = state.get('base_name')
    if order_id is None or not base_name:
        bot.answer_callback_query(call.id, "Сессия истекла."); return
    if dist_id == 'none':
        name = base_name
    elif dist_id in CARGO_DISTANCES:
        name = f"{base_name} {CARGO_DISTANCES[dist_id]}"
    else:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    _set_cname(user_id, order_id, index, name)


@bot.callback_query_handler(func=lambda c: c.data.startswith('medit_cname_pcat_'))
def medit_cname_pcat(call):
    order_id, index, cat_id = _cname_parts(call.data, 'medit_cname_pcat_')
    if order_id is None:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    user_id = call.message.chat.id
    m = types.InlineKeyboardMarkup(row_width=1)
    for cargo_id, cargo in PLATFORM_CARGOS.items():
        if cargo.get('category') == cat_id:
            m.add(types.InlineKeyboardButton(
                cargo.get('name', '—'),
                callback_data=f"medit_cname_pcargo_{order_id}_{index}::{cargo_id}"))
    m.add(types.InlineKeyboardButton(
        "⬅️ Назад", callback_data=f"medit_cargo_name_{order_id}_{index}"))
    cat = PLATFORM_CATEGORIES.get(cat_id, {})
    safe_edit_message_text(
        chat_id=user_id, message_id=call.message.message_id,
        text=f"{cat.get('icon', '📦')} *{cat.get('name', '')}*\n\nВыберите груз:",
        parse_mode='Markdown', reply_markup=m)


@bot.callback_query_handler(func=lambda c: c.data.startswith('medit_cname_pcargo_'))
def medit_cname_pcargo(call):
    order_id, index, cargo_id = _cname_parts(
        call.data, 'medit_cname_pcargo_')
    if order_id is None:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    cargo = PLATFORM_CARGOS.get(cargo_id)
    if not cargo:
        bot.answer_callback_query(call.id, "Груз не найден."); return
    _set_cname(call.message.chat.id, order_id, index,
               cargo.get('name', ''))


def save_master_cargo_name(message):
    user_id = message.chat.id
    state = master_edit_state.get(user_id)
    if not state:
        bot.send_message(user_id, "Сессия истекла."); return
    if (message.text or '').strip().lower() in ('/cancel', 'отмена'):
        master_edit_state.pop(user_id, None)
        _cancel_cargo_edit(user_id, state); return
    text = (message.text or '').strip()
    if len(text) < 2:
        bot.send_message(user_id, "❌ Слишком короткое название. Введите снова (или /cancel):")
        bot.register_next_step_handler(message, save_master_cargo_name); return
    order_id = state['order_id']; index = state['cargo_index']
    cargos = orders_db.get_cargos(order_id)
    if index < len(cargos):
        cargos[index]['cargo_name'] = text
        _save_master_cargos(user_id, order_id, cargos)
    master_edit_state.pop(user_id, None)
    show_master_cargo_card(user_id, order_id, index)


@bot.callback_query_handler(func=lambda c: (
    c.data.startswith('medit_cargo_unit_')
    and not c.data.startswith('medit_cargo_unit_set_')
))
def medit_cargo_unit_router(call):
    rest = call.data.replace('medit_cargo_unit_', '')
    order_id, index = parse_order_index(rest)
    if order_id is None:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    m = types.InlineKeyboardMarkup(row_width=2)
    for unit_id, unit_name in UNITS.items():
        m.add(types.InlineKeyboardButton(
            unit_name,
            callback_data=f"medit_cargo_unit_set_{order_id}_{index}_{unit_id}"))
    m.add(types.InlineKeyboardButton("⬅️ Назад",
                                     callback_data=f"medit_cargo_{order_id}_{index}"))
    safe_edit_message_text(chat_id=call.message.chat.id,
                           message_id=call.message.message_id,
                           text="📏 Выберите единицу измерения:", reply_markup=m)


@bot.callback_query_handler(func=lambda c: c.data.startswith('medit_cargo_unit_set_'))
def medit_cargo_unit_set(call):
    user_id = call.message.chat.id
    rest = call.data.replace('medit_cargo_unit_set_', '')
    order_index, unit_id = rest.rsplit('_', 1)
    order_id, index = parse_order_index(order_index)
    if order_id is None or unit_id not in UNITS:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    cargos = orders_db.get_cargos(order_id)
    if index >= len(cargos):
        bot.answer_callback_query(call.id, "Груз не найден."); return
    cargos[index]['unit'] = UNITS[unit_id]
    if uses_quantity_for_cost(cargos[index].get('unit')):
        refresh_cargo_cost(cargos[index])
    bot.answer_callback_query(call.id, f"✅ {UNITS[unit_id]}")
    _save_master_cargos(user_id, order_id, cargos)
    show_master_cargo_card(user_id, order_id, index)


@bot.callback_query_handler(func=lambda c: c.data.startswith('medit_cargo_qty_'))
def medit_cargo_qty_router(call):
    rest = call.data.replace('medit_cargo_qty_', '')
    order_id, index = parse_order_index(rest)
    if order_id is None:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    user_id = call.message.chat.id
    master_edit_state[user_id] = {'order_id': order_id,
                                  'cargo_index': index,
                                  'action': 'cargo_qty'}
    back = types.InlineKeyboardMarkup(row_width=1)
    back.add(types.InlineKeyboardButton("⬅️ Назад",
                                        callback_data=f"medit_cargo_{order_id}_{index}"))
    safe_edit_message_text(chat_id=user_id, message_id=call.message.message_id,
                           text="🔢 Введите количество:\n\n_Отмена: /cancel_",
                           parse_mode='Markdown', reply_markup=back)
    bot.register_next_step_handler_by_chat_id(user_id, save_master_cargo_qty)


def save_master_cargo_qty(message):
    user_id = message.chat.id
    state = master_edit_state.get(user_id)
    if not state:
        bot.send_message(user_id, "Сессия истекла."); return
    if (message.text or '').strip().lower() in ('/cancel', 'отмена'):
        master_edit_state.pop(user_id, None)
        _cancel_cargo_edit(user_id, state); return
    text = (message.text or '').strip().replace(',', '.')
    try:
        float(text)
    except ValueError:
        bot.send_message(user_id, "❌ Введите число (или /cancel):")
        bot.register_next_step_handler(message, save_master_cargo_qty); return
    order_id = state['order_id']; index = state['cargo_index']
    cargos = orders_db.get_cargos(order_id)
    if index < len(cargos):
        cargos[index]['quantity'] = text.replace('.', ',')
        if uses_quantity_for_cost(cargos[index].get('unit')):
            refresh_cargo_cost(cargos[index])
        _save_master_cargos(user_id, order_id, cargos)
    master_edit_state.pop(user_id, None)
    show_master_cargo_card(user_id, order_id, index)


@bot.callback_query_handler(func=lambda c: c.data.startswith('medit_cargo_mass_'))
def medit_cargo_mass_router(call):
    rest = call.data.replace('medit_cargo_mass_', '')
    order_id, index = parse_order_index(rest)
    if order_id is None:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    user_id = call.message.chat.id
    master_edit_state[user_id] = {'order_id': order_id,
                                  'cargo_index': index,
                                  'action': 'cargo_mass'}
    back = types.InlineKeyboardMarkup(row_width=1)
    back.add(types.InlineKeyboardButton("⬅️ Назад",
                                        callback_data=f"medit_cargo_{order_id}_{index}"))
    safe_edit_message_text(chat_id=user_id, message_id=call.message.message_id,
                           text="⚖️ Введите массу груза (т):\n\n_Отмена: /cancel_",
                           parse_mode='Markdown', reply_markup=back)
    bot.register_next_step_handler_by_chat_id(user_id, save_master_cargo_mass)


def save_master_cargo_mass(message):
    user_id = message.chat.id
    state = master_edit_state.get(user_id)
    if not state:
        bot.send_message(user_id, "Сессия истекла."); return
    if (message.text or '').strip().lower() in ('/cancel', 'отмена'):
        master_edit_state.pop(user_id, None)
        _cancel_cargo_edit(user_id, state); return
    text = (message.text or '').strip().replace(',', '.')
    try:
        float(text)
    except ValueError:
        bot.send_message(user_id, "❌ Введите число (или /cancel):")
        bot.register_next_step_handler(message, save_master_cargo_mass); return
    order_id = state['order_id']; index = state['cargo_index']
    cargos = orders_db.get_cargos(order_id)
    if index < len(cargos):
        cargos[index]['cargo_qty'] = text.replace('.', ',')
        cargos[index]['total_mass_text'] = number_to_text(cargos[index]['cargo_qty'])
        _save_master_cargos(user_id, order_id, cargos)
    master_edit_state.pop(user_id, None)
    show_master_cargo_card(user_id, order_id, index)


@bot.callback_query_handler(func=lambda c: c.data.startswith('medit_cargo_trips_'))
def medit_cargo_trips_router(call):
    rest = call.data.replace('medit_cargo_trips_', '')
    order_id, index = parse_order_index(rest)
    if order_id is None:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    user_id = call.message.chat.id
    master_edit_state[user_id] = {'order_id': order_id,
                                  'cargo_index': index,
                                  'action': 'cargo_trips'}
    back = types.InlineKeyboardMarkup(row_width=1)
    back.add(types.InlineKeyboardButton("⬅️ Назад",
                                        callback_data=f"medit_cargo_{order_id}_{index}"))
    safe_edit_message_text(chat_id=user_id, message_id=call.message.message_id,
                           text="🔁 Введите количество рейсов:\n\n_Отмена: /cancel_",
                           parse_mode='Markdown', reply_markup=back)
    bot.register_next_step_handler_by_chat_id(user_id, save_master_cargo_trips)


def save_master_cargo_trips(message):
    user_id = message.chat.id
    state = master_edit_state.get(user_id)
    if not state:
        bot.send_message(user_id, "Сессия истекла."); return
    if (message.text or '').strip().lower() in ('/cancel', 'отмена'):
        master_edit_state.pop(user_id, None)
        _cancel_cargo_edit(user_id, state); return
    text = (message.text or '').strip().replace(',', '.')
    try:
        float(text)
    except ValueError:
        bot.send_message(user_id, "❌ Введите число (или /cancel):")
        bot.register_next_step_handler(message, save_master_cargo_trips); return
    order_id = state['order_id']; index = state['cargo_index']
    cargos = orders_db.get_cargos(order_id)
    if index < len(cargos):
        cargos[index]['trips'] = text.replace('.', ',')
        _save_master_cargos(user_id, order_id, cargos)
    master_edit_state.pop(user_id, None)
    show_master_cargo_card(user_id, order_id, index)


@bot.callback_query_handler(func=lambda c: (
    c.data.startswith('medit_cargo_places_')
    and not c.data.startswith(('medit_cargo_places_nav_',
                               'medit_cargo_places_num_'))
))
def medit_cargo_places_router(call):
    rest = call.data.replace('medit_cargo_places_', '')
    order_id, index = parse_order_index(rest)
    if order_id is None:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    m = types.InlineKeyboardMarkup(row_width=2)
    m.add(types.InlineKeyboardButton(
        "Навал (нав.)",
        callback_data=f"medit_cargo_places_nav_{order_id}_{index}"),
        types.InlineKeyboardButton(
            "Число",
            callback_data=f"medit_cargo_places_num_{order_id}_{index}"))
    m.add(types.InlineKeyboardButton(
        "⬅️ Назад", callback_data=f"medit_cargo_{order_id}_{index}"))
    safe_edit_message_text(chat_id=call.message.chat.id,
                           message_id=call.message.message_id,
                           text="📦 Выберите тип количества мест:", reply_markup=m)


@bot.callback_query_handler(func=lambda c: c.data.startswith('medit_cargo_places_nav_'))
def medit_cargo_places_nav(call):
    user_id = call.message.chat.id
    rest = call.data.replace('medit_cargo_places_nav_', '')
    order_id, index = parse_order_index(rest)
    if order_id is None:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    cargos = orders_db.get_cargos(order_id)
    if index < len(cargos):
        cargos[index]['places'] = 'нав.'
        bot.answer_callback_query(call.id, "✅ Навал")
        _save_master_cargos(user_id, order_id, cargos)
    show_master_cargo_card(user_id, order_id, index)


@bot.callback_query_handler(func=lambda c: c.data.startswith('medit_cargo_places_num_'))
def medit_cargo_places_num(call):
    user_id = call.message.chat.id
    rest = call.data.replace('medit_cargo_places_num_', '')
    order_id, index = parse_order_index(rest)
    if order_id is None:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    master_edit_state[user_id] = {'order_id': order_id,
                                  'cargo_index': index,
                                  'action': 'cargo_places'}
    back = types.InlineKeyboardMarkup(row_width=1)
    back.add(types.InlineKeyboardButton(
        "⬅️ Назад", callback_data=f"medit_cargo_{order_id}_{index}"))
    safe_edit_message_text(chat_id=user_id, message_id=call.message.message_id,
                           text="📦 Введите число грузовых мест:\n\n_Отмена: /cancel_",
                           parse_mode='Markdown', reply_markup=back)
    bot.register_next_step_handler_by_chat_id(user_id, save_master_cargo_places)


def save_master_cargo_places(message):
    user_id = message.chat.id
    state = master_edit_state.get(user_id)
    if not state:
        bot.send_message(user_id, "Сессия истекла."); return
    if (message.text or '').strip().lower() in ('/cancel', 'отмена'):
        master_edit_state.pop(user_id, None)
        _cancel_cargo_edit(user_id, state); return
    try:
        num = int((message.text or '').strip())
    except ValueError:
        bot.send_message(user_id, "❌ Введите целое число (или /cancel):")
        bot.register_next_step_handler(message, save_master_cargo_places); return
    order_id = state['order_id']; index = state['cargo_index']
    cargos = orders_db.get_cargos(order_id)
    if index < len(cargos):
        cargos[index]['places'] = str(num)
        _save_master_cargos(user_id, order_id, cargos)
    master_edit_state.pop(user_id, None)
    show_master_cargo_card(user_id, order_id, index)


@bot.callback_query_handler(func=lambda c: c.data.startswith('medit_cargo_del_'))
def medit_cargo_delete(call):
    user_id = call.message.chat.id
    rest = call.data.replace('medit_cargo_del_', '')
    order_id, index = parse_order_index(rest)
    if order_id is None:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    cargos = orders_db.get_cargos(order_id)
    if index >= len(cargos):
        bot.answer_callback_query(call.id, "Груз не найден."); return
    if len(cargos) <= 1:
        bot.answer_callback_query(
            call.id, "⚠️ Нельзя удалить единственный груз.", show_alert=True)
        return
    removed = cargos.pop(index)
    bot.answer_callback_query(
        call.id, f"🗑 Удалён: {removed.get('cargo_name', '')[:30]}")
    _save_master_cargos(user_id, order_id, cargos)
    show_master_cargos_menu(user_id, order_id, call.message.message_id)


def show_calc_menu(user_id, order_id, message_id=None):
    order = orders_db.get_order(order_id)
    if not order: return
    cargos = orders_db.get_cargos(order_id)
    text = "💰 *Рассчитать стоимость*\n\nВыберите груз:\n"
    for i, c in enumerate(cargos, 1):
        text += (f"\n*{i}.* {c.get('cargo_name', '')[:30]}\n"
                 f"   Цена: {c.get('price', '—')} | НДС: {c.get('vat_rate', '—')} | "
                 f"С НДС: {c.get('total_with_vat', '—')}\n")
    if order.get('total_cost'):
        text += f"\n💰 *Итого без НДС:* {order['total_cost']} руб.\n"
    if order.get('total_with_vat'):
        text += f"💰 *Итого с НДС:* {order['total_with_vat']} руб.\n"
    m = types.InlineKeyboardMarkup(row_width=1)
    for i, c in enumerate(cargos):
        m.add(types.InlineKeyboardButton(f"💰 {i+1}. {c.get('cargo_name', '')[:25]}",
                                         callback_data=f"calc_cargo_{order_id}_{i}"))
    m.add(types.InlineKeyboardButton("📋 К заявке", callback_data=f"view_order_{order_id}"))
    m.add(types.InlineKeyboardButton("💰 К выбору груза", callback_data=f"medit_calc_{order_id}"))
    safe_edit_message_text(chat_id=user_id, message_id=message_id, text=text,
                           parse_mode='Markdown', reply_markup=m)


# =============================================================
# РОУТЕРЫ РЕДАКТИРОВАНИЯ
# =============================================================
@bot.callback_query_handler(func=lambda c: c.data.startswith('medit_')
                            and c.data.count('_') == 1)
def medit_back_to_main(call):
    show_master_edit_menu(call.message.chat.id,
                          int(call.data.replace('medit_', '')),
                          call.message.message_id)


@bot.callback_query_handler(func=lambda c: c.data.startswith('medit_existing_'))
def medit_existing_router(call):
    show_edit_existing_menu(call.message.chat.id,
                            int(call.data.replace('medit_existing_', '')),
                            call.message.message_id)


@bot.callback_query_handler(func=lambda c: c.data.startswith('medit_add_')
                            and not c.data.startswith('medit_addcargo_'))
def medit_add_router(call):
    show_add_data_menu(call.message.chat.id,
                       int(call.data.replace('medit_add_', '')),
                       call.message.message_id)


@bot.callback_query_handler(func=lambda c: c.data.startswith('medit_addcargo_'))
def medit_addcargo_router(call):
    rest = call.data.replace('medit_addcargo_', '')
    order_id, index = parse_order_index(rest)
    if order_id is None:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    show_add_cargo_menu(call.message.chat.id, order_id, index, call.message.message_id)


@bot.callback_query_handler(func=lambda c: c.data.startswith('medit_calc_'))
def medit_calc_router(call):
    show_calc_menu(call.message.chat.id,
                   int(call.data.replace('medit_calc_', '')),
                   call.message.message_id)


# =============================================================
# РЕДАКТИРОВАНИЕ ПОЛЕЙ
# =============================================================
@bot.callback_query_handler(func=lambda c: c.data.startswith('medit_field_'))
def medit_field_router(call):
    user_id = call.message.chat.id
    rest = call.data.replace('medit_field_', '')
    parts = rest.rsplit('_', 1)
    if len(parts) != 2:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    try:
        order_id = int(parts[0])
    except ValueError:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    field = parts[1]
    order = orders_db.get_order(order_id)
    if not order: return
    master_edit_state[user_id] = {'order_id': order_id, 'field': field}
    back = types.InlineKeyboardMarkup(row_width=1)
    back.add(types.InlineKeyboardButton("⬅️ Назад",
                                        callback_data=f"medit_existing_{order_id}"))
    if field == 'waybill':
        safe_edit_message_text(chat_id=user_id, message_id=call.message.message_id,
                               text="📄 Введите новый номер путевого:\n\n_Отмена: /cancel_",
                               parse_mode='Markdown', reply_markup=back)
        bot.register_next_step_handler_by_chat_id(user_id, save_medit_field)
    elif field == 'date':
        m = types.InlineKeyboardMarkup(row_width=2)
        m.add(types.InlineKeyboardButton("📅 Сегодня", callback_data=f"medit_date_{order_id}_today"),
              types.InlineKeyboardButton("📅 Вчера", callback_data=f"medit_date_{order_id}_yesterday"))
        m.add(types.InlineKeyboardButton("📅 Ввести вручную",
                                         callback_data=f"medit_date_{order_id}_manual"))
        m.add(types.InlineKeyboardButton("⬅️ Назад", callback_data=f"medit_existing_{order_id}"))
        safe_edit_message_text(chat_id=user_id, message_id=call.message.message_id,
                               text="📅 Выберите дату:", reply_markup=m)
    elif field == 'trailer':
        safe_edit_message_text(chat_id=user_id, message_id=call.message.message_id,
                               text="🚚 Введите номер прицепа (или «-»):\n\n_Отмена: /cancel_",
                               parse_mode='Markdown', reply_markup=back)
        bot.register_next_step_handler_by_chat_id(user_id, save_medit_field)
    elif field == 'car':
        safe_edit_message_text(chat_id=user_id, message_id=call.message.message_id,
                               text="🔢 Введите марку и госномер:\n\n_Отмена: /cancel_",
                               parse_mode='Markdown', reply_markup=back)
        bot.register_next_step_handler_by_chat_id(user_id, save_medit_field)
    elif field == 'driver':
        safe_edit_message_text(chat_id=user_id, message_id=call.message.message_id,
                               text="👤 Введите ФИО водителя:\n\n_Отмена: /cancel_",
                               parse_mode='Markdown', reply_markup=back)
        bot.register_next_step_handler_by_chat_id(user_id, save_medit_field)
    elif field == 'loading':
        safe_edit_message_text(chat_id=user_id, message_id=call.message.message_id,
                               text="📍 Введите пункт погрузки:\n\n_Отмена: /cancel_",
                               parse_mode='Markdown', reply_markup=back)
        bot.register_next_step_handler_by_chat_id(user_id, save_medit_field)
    elif field == 'unloading':
        safe_edit_message_text(chat_id=user_id, message_id=call.message.message_id,
                               text="🏁 Введите пункт разгрузки:\n\n_Отмена: /cancel_",
                               parse_mode='Markdown', reply_markup=back)
        bot.register_next_step_handler_by_chat_id(user_id, save_medit_field)


def save_medit_field(message):
    user_id = message.chat.id
    if message.text and message.text.strip().lower() in ('/cancel', 'отмена'):
        state = master_edit_state.pop(user_id, None)
        bot.send_message(user_id, "❌ Действие отменено.")
        if state and state.get('order_id'):
            show_master_edit_menu(user_id, state['order_id'])
        return
    state = master_edit_state.get(user_id)
    if not state:
        bot.send_message(user_id, "Сессия истекла."); return
    order_id = state['order_id']; field = state['field']; value = message.text.strip()
    if field == 'waybill' and not is_valid_waybill_number(value):
        bot.send_message(
            user_id,
            "❌ Введите номер путевого листа (например, 11784), "
            "а не кнопку меню:")
        bot.register_next_step_handler(message, save_medit_field)
        return
    field_map = {'waybill': 'waybill_number', 'trailer': 'trailer_info',
                 'loading': 'loading_point', 'unloading': 'unloading_point',
                 'driver': 'driver_name'}
    if field == 'car':
        parts = value.rsplit(' ', 1)
        if len(parts) == 2:
            orders_db.update_order_field(order_id, 'car_model', parts[0],
                                         actor_id=user_id)
            orders_db.update_order_field(order_id, 'car_plate', parts[1],
                                         actor_id=user_id)
        else:
            orders_db.update_order_field(order_id, 'car_model', value,
                                         actor_id=user_id)
    elif field in field_map:
        orders_db.update_order_field(order_id, field_map[field], value,
                                     actor_id=user_id)
    try:
        merged = rebuild_word_from_order(order_id)
        if merged:
            bot.send_message(user_id, "✅ Поле обновлено. Документ пересоздан:")
            with open(merged, 'rb') as f:
                bot.send_document(user_id, f, caption=f"📄 Заявка №{order_id}")
    except Exception as e:
        bot.send_message(user_id, f"⚠️ Поле сохранено, но Word не пересоздан: {e}")
    master_edit_state.pop(user_id, None)
    show_edit_existing_menu(user_id, order_id)


@bot.callback_query_handler(func=lambda c: c.data.startswith('medit_date_'))
def medit_date_router(call):
    user_id = call.message.chat.id
    rest = call.data.replace('medit_date_', '')
    parts = rest.rsplit('_', 1)
    if len(parts) != 2:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    try:
        order_id = int(parts[0])
    except ValueError:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    mode = parts[1]
    if mode == 'manual':
        master_edit_state[user_id] = {'order_id': order_id, 'field': 'date'}
        back = types.InlineKeyboardMarkup(row_width=1)
        back.add(types.InlineKeyboardButton("⬅️ Назад",
                                            callback_data=f"medit_existing_{order_id}"))
        safe_edit_message_text(chat_id=user_id, message_id=call.message.message_id,
                               text="📅 Введите дату *ДД.ММ.ГГ* (например, `06.10.26`):\n\n_Отмена: /cancel_",
                               parse_mode='Markdown', reply_markup=back)
        bot.register_next_step_handler_by_chat_id(user_id, save_medit_date_manual); return
    if mode == 'today':
        d = datetime.now()
    elif mode == 'yesterday':
        d = datetime.now() - timedelta(days=1)
    else:
        return
    orders_db.update_order_field(order_id, 'date', d.strftime("%d.%m.%y"),
                                 actor_id=user_id)
    try:
        merged = rebuild_word_from_order(order_id)
        if merged:
            with open(merged, 'rb') as f:
                bot.send_document(user_id, f, caption=f"📄 Заявка №{order_id}")
    except Exception as e:
        logger.exception(f"Ошибка Word: {e}")
    show_edit_existing_menu(user_id, order_id, call.message.message_id)


def save_medit_date_manual(message):
    user_id = message.chat.id
    if message.text and message.text.strip().lower() in ('/cancel', 'отмена'):
        state = master_edit_state.pop(user_id, None)
        bot.send_message(user_id, "❌ Действие отменено.")
        if state and state.get('order_id'):
            show_master_edit_menu(user_id, state['order_id'])
        return
    state = master_edit_state.get(user_id)
    if not state: return
    order_id = state['order_id']
    text = message.text.strip().replace('/', '.').replace('-', '.')
    date_obj = None
    for fmt in ("%d.%m.%Y", "%d.%m.%y"):
        try:
            date_obj = datetime.strptime(text, fmt); break
        except ValueError:
            continue
    if not date_obj:
        bot.send_message(user_id,
                         "❌ Неверный формат. Введите *ДД.ММ.ГГ* или /cancel:",
                         parse_mode='Markdown')
        bot.register_next_step_handler(message, save_medit_date_manual); return
    orders_db.update_order_field(order_id, 'date', date_obj.strftime("%d.%m.%y"),
                                 actor_id=user_id)
    try:
        merged = rebuild_word_from_order(order_id)
        if merged:
            with open(merged, 'rb') as f:
                bot.send_document(user_id, f, caption=f"📄 Заявка №{order_id}")
    except Exception as e:
        logger.exception(f"Ошибка Word: {e}")
    master_edit_state.pop(user_id, None)
    show_edit_existing_menu(user_id, order_id)


# =============================================================
# РЕДАКТИРОВАНИЕ ГРУЗА
# =============================================================
@bot.callback_query_handler(func=lambda c: c.data.startswith('medit_set_qty_'))
def medit_set_qty(call):
    rest = call.data.replace('medit_set_qty_', '')
    order_id, index = parse_order_index(rest)
    if order_id is None:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    master_edit_state[call.message.chat.id] = {'order_id': order_id,
                                               'cargo_index': index,
                                               'action': 'set_qty'}
    back = types.InlineKeyboardMarkup(row_width=1)
    back.add(types.InlineKeyboardButton("⬅️ Назад",
                                        callback_data=f"medit_addcargo_{order_id}_{index}"))
    safe_edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id,
                           text="🔢 Введите количество:\n\n_Отмена: /cancel_",
                           parse_mode='Markdown', reply_markup=back)
    bot.register_next_step_handler_by_chat_id(call.message.chat.id, save_cargo_qty)


def save_cargo_qty(message):
    user_id = message.chat.id
    if message.text and message.text.strip().lower() in ('/cancel', 'отмена'):
        state = master_edit_state.pop(user_id, None)
        bot.send_message(user_id, "❌ Отменено.")
        if state and state.get('order_id'):
            show_master_edit_menu(user_id, state['order_id'])
        return
    state = master_edit_state.get(user_id)
    if not state:
        bot.send_message(user_id, "Сессия истекла."); return
    text = message.text.strip().replace(',', '.')
    try:
        float(text)
    except ValueError:
        bot.send_message(user_id, "❌ Введите число (или /cancel):")
        bot.register_next_step_handler(message, save_cargo_qty); return
    order_id = state['order_id']; index = state['cargo_index']
    cargos = orders_db.get_cargos(order_id)
    recalculated = False
    if index < len(cargos):
        cargos[index]['quantity'] = text.replace('.', ',')
        if uses_quantity_for_cost(cargos[index].get('unit')):
            recalculated = refresh_cargo_cost(cargos[index])
        orders_db.save_cargos(order_id, cargos, actor_id=user_id)
        if recalculated:
            orders_db.recalculate_order_totals(order_id)
    try:
        merged = rebuild_word_from_order(order_id)
        if merged:
            with open(merged, 'rb') as f:
                bot.send_document(user_id, f, caption=f"📄 Заявка №{order_id}")
    except Exception as e:
        logger.exception(f"Ошибка Word: {e}")
    master_edit_state.pop(user_id, None)
    show_add_cargo_menu(user_id, order_id, index)


@bot.callback_query_handler(func=lambda c: c.data.startswith('medit_equal_'))
def medit_equal(call):
    user_id = call.message.chat.id
    rest = call.data.replace('medit_equal_', '')
    order_id, index = parse_order_index(rest)
    if order_id is None:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    cargos = orders_db.get_cargos(order_id)
    recalculated = False
    if index < len(cargos):
        cargos[index]['quantity'] = cargos[index].get('cargo_qty', '')
        if uses_quantity_for_cost(cargos[index].get('unit')):
            recalculated = refresh_cargo_cost(cargos[index])
        orders_db.save_cargos(order_id, cargos, actor_id=user_id)
        if recalculated:
            orders_db.recalculate_order_totals(order_id)
    bot.answer_callback_query(call.id, "✅ Количество = масса")
    try:
        merged = rebuild_word_from_order(order_id)
        if merged:
            with open(merged, 'rb') as f:
                bot.send_document(call.message.chat.id, f, caption=f"📄 Заявка №{order_id}")
    except Exception as e:
        logger.exception(f"Ошибка Word: {e}")
    show_add_cargo_menu(call.message.chat.id, order_id, index, call.message.message_id)


@bot.callback_query_handler(func=lambda c: (
    c.data.startswith('medit_places_')
    and not c.data.startswith('medit_places_nav_')
    and not c.data.startswith('medit_places_num_')
))
def medit_places_router(call):
    rest = call.data.replace('medit_places_', '')
    order_id, index = parse_order_index(rest)
    if order_id is None:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    m = types.InlineKeyboardMarkup(row_width=2)
    m.add(types.InlineKeyboardButton("Навал (нав.)",
                                     callback_data=f"medit_places_nav_{order_id}_{index}"),
          types.InlineKeyboardButton("Число",
                                     callback_data=f"medit_places_num_{order_id}_{index}"))
    m.add(types.InlineKeyboardButton("⬅️ Назад",
                                     callback_data=f"medit_addcargo_{order_id}_{index}"))
    safe_edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id,
                           text="📦 Выберите тип количества мест:", reply_markup=m)


@bot.callback_query_handler(func=lambda c: c.data.startswith('medit_places_nav_'))
def medit_places_nav(call):
    user_id = call.message.chat.id
    rest = call.data.replace('medit_places_nav_', '')
    order_id, index = parse_order_index(rest)
    if order_id is None:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    cargos = orders_db.get_cargos(order_id)
    if index < len(cargos):
        cargos[index]['places'] = 'нав.'
        orders_db.save_cargos(order_id, cargos, actor_id=user_id)
    try:
        merged = rebuild_word_from_order(order_id)
        if merged:
            with open(merged, 'rb') as f:
                bot.send_document(call.message.chat.id, f, caption=f"📄 Заявка №{order_id}")
    except Exception as e:
        logger.exception(f"Ошибка Word: {e}")
    show_add_cargo_menu(call.message.chat.id, order_id, index, call.message.message_id)


@bot.callback_query_handler(func=lambda c: c.data.startswith('medit_places_num_'))
def medit_places_num(call):
    rest = call.data.replace('medit_places_num_', '')
    order_id, index = parse_order_index(rest)
    if order_id is None:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    master_edit_state[call.message.chat.id] = {'order_id': order_id,
                                               'cargo_index': index,
                                               'action': 'set_places'}
    back = types.InlineKeyboardMarkup(row_width=1)
    back.add(types.InlineKeyboardButton("⬅️ Назад",
                                        callback_data=f"medit_addcargo_{order_id}_{index}"))
    safe_edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id,
                           text="📦 Введите число грузовых мест:\n\n_Отмена: /cancel_",
                           parse_mode='Markdown', reply_markup=back)
    bot.register_next_step_handler_by_chat_id(call.message.chat.id, save_cargo_places)


def save_cargo_places(message):
    user_id = message.chat.id
    if message.text and message.text.strip().lower() in ('/cancel', 'отмена'):
        state = master_edit_state.pop(user_id, None)
        bot.send_message(user_id, "❌ Отменено.")
        if state and state.get('order_id'):
            show_master_edit_menu(user_id, state['order_id'])
        return
    state = master_edit_state.get(user_id)
    if not state:
        bot.send_message(user_id, "Сессия истекла."); return
    try:
        num = int(message.text.strip())
    except ValueError:
        bot.send_message(user_id, "❌ Введите целое число (или /cancel):")
        bot.register_next_step_handler(message, save_cargo_places); return
    order_id = state['order_id']; index = state['cargo_index']
    cargos = orders_db.get_cargos(order_id)
    if index < len(cargos):
        cargos[index]['places'] = str(num)
        orders_db.save_cargos(order_id, cargos, actor_id=user_id)
    try:
        merged = rebuild_word_from_order(order_id)
        if merged:
            with open(merged, 'rb') as f:
                bot.send_document(user_id, f, caption=f"📄 Заявка №{order_id}")
    except Exception as e:
        logger.exception(f"Ошибка Word: {e}")
    master_edit_state.pop(user_id, None)
    show_add_cargo_menu(user_id, order_id, index)


# =============================================================
# РАСЧЁТ СТОИМОСТИ
# =============================================================
@bot.callback_query_handler(func=lambda c: c.data.startswith('calc_cargo_'))
def calc_cargo_router(call):
    rest = call.data.replace('calc_cargo_', '')
    order_id, index = parse_order_index(rest)
    if order_id is None:
        bot.answer_callback_query(call.id, "Ошибка данных."); return
    user_id = call.message.chat.id
    order = orders_db.get_order(order_id)
    if not order or not orders_db.can_access_order(order, user_id):
        bot.answer_callback_query(call.id, "⛔ Нет доступа."); return
    cargos = orders_db.get_cargos(order_id)
    if index >= len(cargos):
        bot.answer_callback_query(call.id, "Груз не найден."); return
    master_edit_state[user_id] = {'order_id': order_id, 'cargo_index': index,
                                  'cargos': cargos, 'action': 'calc'}
    cargo = cargos[index]
    back = types.InlineKeyboardMarkup(row_width=1)
    back.add(types.InlineKeyboardButton("⬅️ Назад", callback_data=f"medit_calc_{order_id}"))
    safe_edit_message_text(chat_id=user_id, message_id=call.message.message_id,
                           text=(f"💰 *Расчёт для груза {index+1}*\n\n"
                                 f"📦 {cargo.get('cargo_name', '-')}\n"
                                 f"⚖️ Масса: {cargo.get('cargo_qty', '-')}\n\n"
                                 f"Введите *цену за единицу* (руб):\n\n_Отмена: /cancel_"),
                           parse_mode='Markdown', reply_markup=back)
    bot.register_next_step_handler_by_chat_id(user_id, save_master_price)


def save_master_price(message):
    user_id = message.chat.id
    if message.text and message.text.strip().lower() in ('/cancel', 'отмена'):
        state = master_edit_state.pop(user_id, None)
        bot.send_message(user_id, "❌ Отменено.")
        if state and state.get('order_id'):
            show_master_edit_menu(user_id, state['order_id'])
        return
    state = master_edit_state.get(user_id)
    if not state:
        bot.send_message(user_id, "Сессия истекла."); return
    text = message.text.strip().replace(',', '.').replace(' ', '')
    try:
        price = float(text)
    except ValueError:
        bot.send_message(user_id, "❌ Введите число (или /cancel):")
        bot.register_next_step_handler(message, save_master_price); return
    index = state['cargo_index']
    state['cargos'][index]['price'] = price
    m = types.InlineKeyboardMarkup(row_width=2)
    m.add(types.InlineKeyboardButton("Без НДС", callback_data="master_vat_none"),
          types.InlineKeyboardButton("НДС 20%", callback_data="master_vat_20"))
    m.add(types.InlineKeyboardButton("⬅️ Назад",
                                     callback_data=f"calc_cargo_{state['order_id']}_{index}"))
    bot.send_message(user_id, f"💰 Цена: {price} руб.\n\nВыберите НДС:", reply_markup=m)


@bot.callback_query_handler(func=lambda c: c.data in ('master_vat_none', 'master_vat_20'))
def save_master_vat(call):
    user_id = call.message.chat.id
    state = master_edit_state.get(user_id)
    if not state:
        bot.answer_callback_query(call.id, "Сессия истекла."); return
    index = state['cargo_index']; order_id = state['order_id']
    cargos = state['cargos']; cargo = cargos[index]
    if call.data == 'master_vat_20':
        cargo['vat_rate'] = '20%'
    else:
        cargo['vat_rate'] = 'Без НДС'
    refresh_cargo_cost(cargo)
    orders_db.save_cargos(order_id, cargos, actor_id=user_id)
    orders_db.recalculate_order_totals(order_id)
    try:
        merged = rebuild_word_from_order(order_id)
        if merged:
            with open(merged, 'rb') as f:
                bot.send_document(user_id, f, caption=f"📄 Заявка №{order_id} (обновлено)")
    except Exception as e:
        logger.exception(f"Ошибка Word: {e}")
    master_edit_state.pop(user_id, None)
    show_calc_menu(user_id, order_id, call.message.message_id)