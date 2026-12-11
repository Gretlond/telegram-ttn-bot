from types import SimpleNamespace

import pytest


def make_message(user_id, text):
    return SimpleNamespace(chat=SimpleNamespace(id=user_id), text=text)


def make_callback(user_id, data):
    return SimpleNamespace(
        id="callback-id",
        data=data,
        message=SimpleNamespace(
            chat=SimpleNamespace(id=user_id),
            message_id=77,
        ),
    )


@pytest.fixture
def bot_calls(monkeypatch):
    """Перехватывает отправку сообщений и регистрацию next-step обработчиков."""
    from config import bot

    sent = []
    by_chat = []
    by_message = []
    edits = []
    answers = []
    cleared = []

    def send_message(*args, **kwargs):
        sent.append((args, kwargs))
        return SimpleNamespace(message_id=1)

    def edit_message_text(**kwargs):
        edits.append(kwargs)

    monkeypatch.setattr(bot, "send_message", send_message)
    monkeypatch.setattr(bot, "edit_message_text", edit_message_text)
    monkeypatch.setattr(bot, "answer_callback_query",
                        lambda *a, **k: answers.append((a, k)))
    monkeypatch.setattr(bot, "clear_step_handler_by_chat_id",
                        lambda chat_id: cleared.append(chat_id))
    monkeypatch.setattr(bot, "register_next_step_handler_by_chat_id",
                        lambda chat_id, fn, *a, **k: by_chat.append((chat_id, fn)))
    monkeypatch.setattr(bot, "register_next_step_handler",
                        lambda message, fn, *a, **k: by_message.append((message, fn)))

    return SimpleNamespace(sent=sent, by_chat=by_chat, by_message=by_message,
                           edits=edits, answers=answers, cleared=cleared)


@pytest.fixture
def platform_module():
    import driver_order_platform
    return driver_order_platform


@pytest.fixture
def cargo_module():
    import driver_order_cargo
    return driver_order_cargo


@pytest.fixture
def start_module():
    import driver_order_start
    return driver_order_start


@pytest.fixture
def summary_module():
    import driver_order_summary
    return driver_order_summary


def last_sent_text(calls):
    assert calls.sent
    args, _ = calls.sent[-1]
    return args[1] if len(args) > 1 else ""


def test_platform_places_valid_and_invalid(bot_calls, platform_module):
    p = platform_module
    uid = 101
    p.user_data[uid] = {"temp_qty": "2.5"}

    p.get_platform_places(make_message(uid, "abc"))
    assert p.user_data[uid].get("temp_places") is None
    assert "целое число" in last_sent_text(bot_calls)
    assert bot_calls.by_chat[-1] == (uid, p.get_platform_places)

    p.user_data[uid] = {}
    p.get_platform_places(make_message(uid, "11"))
    assert p.user_data[uid]["temp_places"] == "11"
    assert bot_calls.by_chat[-1] == (uid, p.get_platform_mass)


def test_platform_quantity_valid_and_invalid(bot_calls, platform_module):
    p = platform_module
    uid = 102
    p.user_data[uid] = {}

    p.get_platform_cargo_qty(make_message(uid, "abc"))
    assert "Введите число" in last_sent_text(bot_calls)
    assert bot_calls.by_chat[-1] == (uid, p.get_platform_cargo_qty)

    p.user_data[uid] = {}
    p.get_platform_cargo_qty(make_message(uid, "2,5"))
    assert p.user_data[uid]["temp_qty"] == "2.5"
    assert bot_calls.by_chat[-1] == (uid, p.get_platform_places)
    assert "количество грузовых мест" in last_sent_text(bot_calls)
    markup = bot_calls.sent[-1][1].get("reply_markup")
    assert markup is not None
    buttons = [button.text.lower() for row in markup.keyboard for button in row]
    assert any("число" in button for button in buttons)
    assert any("навал" in button for button in buttons)


def test_platform_places_nav_button(bot_calls, platform_module):
    p = platform_module
    uid = 109
    p.user_data[uid] = {}

    p.handle_p_places_nav(make_callback(uid, "p_places_nav"))

    assert p.user_data[uid]["temp_places"] == "нав."
    assert bot_calls.by_chat[-1] == (uid, p.get_platform_mass)
    assert uid in bot_calls.cleared
    assert "нав." in bot_calls.edits[-1]["text"]

    p.user_data[uid].update({
        "temp_cargo_name": "Песок",
        "temp_unit": "тн",
        "temp_qty": "10",
    })
    p.get_platform_mass(make_message(uid, "20"))
    assert p.user_data[uid]["cargos"][0]["places"] == "нав."


def test_platform_places_number_button(bot_calls, platform_module):
    p = platform_module
    uid = 110
    p.user_data[uid] = {}

    p.handle_p_places_num(make_callback(uid, "p_places_num"))

    assert bot_calls.by_chat[-1] == (uid, p.get_platform_places)
    assert uid in bot_calls.cleared
    assert "Введите" in bot_calls.edits[-1]["text"]


def test_platform_places_accepts_naval_text(bot_calls, platform_module):
    p = platform_module
    uid = 111
    p.user_data[uid] = {}

    p.get_platform_places(make_message(uid, "Навал."))

    assert p.user_data[uid]["temp_places"] == "нав."
    assert bot_calls.by_chat[-1] == (uid, p.get_platform_mass)


def test_platform_mass_invalid_and_valid(bot_calls, platform_module):
    p = platform_module
    uid = 103
    p.user_data[uid] = {}

    p.get_platform_mass(make_message(uid, "abc"))
    assert "Введите массу" in last_sent_text(bot_calls)
    assert bot_calls.by_chat[-1] == (uid, p.get_platform_mass)

    p.user_data[uid] = {
        "temp_cargo_name": "Песок",
        "temp_unit": "тн",
        "temp_qty": "10",
        "temp_places": "5",
    }
    p.get_platform_mass(make_message(uid, "20"))
    cargo = p.user_data[uid]["cargos"][0]
    assert cargo["cargo_name"] == "Песок"
    assert cargo["unit"] == "тн"
    assert cargo["quantity"] == "10"
    assert cargo["places"] == "5"
    assert cargo["cargo_qty"] == "20"


def test_platform_handlers_survive_non_text(bot_calls, platform_module):
    p = platform_module
    uid = 104
    p.user_data[uid] = {}

    p.get_platform_cargo_qty(make_message(uid, None))
    assert bot_calls.by_chat[-1] == (uid, p.get_platform_cargo_qty)

    p.get_platform_places(make_message(uid, None))
    assert bot_calls.by_chat[-1] == (uid, p.get_platform_places)

    p.get_platform_mass(make_message(uid, None))
    assert bot_calls.by_chat[-1] == (uid, p.get_platform_mass)


def test_standard_trips_valid_invalid_and_non_text(bot_calls, cargo_module):
    c = cargo_module
    from database import CARS

    car_id, car = next((k, v) for k, v in CARS.items() if v.get("capacity"))
    uid = 105
    c.user_data[uid] = {"car_id": car_id, "temp_cargo_name": "Песок"}

    c.get_trips(make_message(uid, "abc"))
    assert "Введите число" in last_sent_text(bot_calls)
    assert bot_calls.by_message[-1][1] is c.get_trips

    c.get_trips(make_message(uid, None))
    assert bot_calls.by_message[-1][1] is c.get_trips

    c.user_data[uid] = {"car_id": car_id, "temp_cargo_name": "Песок"}
    c.get_trips(make_message(uid, "2"))
    assert c.user_data[uid]["temp_trips"] == "2"
    assert c.user_data[uid]["temp_cargo_qty"]


def test_waybill_empty_value_is_asked_again(bot_calls, start_module):
    s = start_module
    uid = 106
    s.user_data[uid] = {}

    s.get_waybill_number(make_message(uid, "   "))
    assert "номер путевого" in last_sent_text(bot_calls)
    assert bot_calls.by_chat[-1] == (uid, s.get_waybill_number)

    s.get_waybill_number(make_message(uid, " 123 "))
    assert s.user_data[uid]["waybill_number"] == "123"


def test_waybill_menu_button_is_rejected(bot_calls, start_module):
    s = start_module
    uid = 124
    s.user_data[uid] = {}

    s.get_waybill_number(make_message(uid, "🚛 Я водитель"))

    assert "waybill_number" not in s.user_data[uid]
    assert "номер путевого" in last_sent_text(bot_calls)
    assert bot_calls.by_chat[-1] == (uid, s.get_waybill_number)


def test_driver_edit_waybill_rejects_menu_button(bot_calls, summary_module):
    m = summary_module
    uid = 125
    m.user_data[uid] = {"editing": True, "waybill_number": "11784"}

    m.save_waybill(make_message(uid, "🚛 Я водитель"))

    assert m.user_data[uid]["waybill_number"] == "11784"
    assert "номер путевого" in last_sent_text(bot_calls)
    assert bot_calls.by_chat[-1] == (uid, m.save_waybill)


def test_waybill_validator_rejects_menu_buttons():
    from utils import is_valid_waybill_number

    assert not is_valid_waybill_number("🚛 Я водитель")
    assert not is_valid_waybill_number("👨‍💼 Я мастер")
    assert not is_valid_waybill_number("/start")
    assert not is_valid_waybill_number("")
    assert is_valid_waybill_number("11784")
    assert is_valid_waybill_number("АБ-123")


def test_custom_date_valid_invalid_and_non_text(bot_calls, start_module):
    s = start_module
    uid = 107
    s.user_data[uid] = {}

    s.get_custom_date(make_message(uid, "32.13.26"))
    assert "Неверный формат" in last_sent_text(bot_calls)
    assert bot_calls.by_message[-1][1] is s.get_custom_date

    s.get_custom_date(make_message(uid, None))
    assert bot_calls.by_message[-1][1] is s.get_custom_date

    s.get_custom_date(make_message(uid, "22.10.26"))
    assert (s.user_data[uid]["day"], s.user_data[uid]["month"],
            s.user_data[uid]["year"]) == ("22", "10", "26")


def test_edit_cargo_handlers_survive_non_text(bot_calls, summary_module):
    m = summary_module
    uid = 108
    m.user_data[uid] = {
        "editing_cargo_idx": 0,
        "cargos": [{"cargo_name": "Песок", "cargo_qty": "10", "trips": "1"}],
    }

    m.save_edit_cargo_trips(make_message(uid, None))
    assert "Введите число" in last_sent_text(bot_calls)
    assert bot_calls.by_message[-1][1] is m.save_edit_cargo_trips

    m.save_edit_cargo_mass(make_message(uid, None))
    assert bot_calls.by_message[-1][1] is m.save_edit_cargo_mass


def test_main_keyboard_is_persistent():
    from keyboards import get_main_keyboard

    keyboard = get_main_keyboard()

    assert keyboard.is_persistent is True


def test_trailer_keyboard_shows_only_number():
    from database import TRAILERS
    from keyboards import get_trailer_keyboard

    keyboard = get_trailer_keyboard()
    labels = [button.text for row in keyboard.keyboard for button in row]

    for trailer in TRAILERS.values():
        assert trailer["plate"] in labels
        assert f"{trailer['model']} ({trailer['plate']})" not in labels


def test_trailer_selection_saves_only_number(bot_calls, start_module):
    from database import TRAILERS

    uid = 112
    tr_id, trailer = next(iter(TRAILERS.items()))
    start_module.user_data[uid] = {"car_type": "platform"}

    start_module.handle_trailer_selection(
        make_callback(uid, f"select_trailer_{tr_id}")
    )

    assert start_module.user_data[uid]["trailer_info"] == trailer["plate"]
    assert trailer["plate"] in bot_calls.edits[-1]["text"]
    assert trailer["model"] not in bot_calls.edits[-1]["text"]
    assert bot_calls.by_chat[-1] == (uid, start_module.get_waybill_number)


def _callback_data(markup):
    assert markup is not None
    return [button.callback_data for row in markup.keyboard for button in row]


def test_tipper_car_skips_trailer_step(bot_calls, start_module, monkeypatch):
    from database import CARS

    uid = 114
    monkeypatch.setitem(CARS, "test_tipper", {
        "model": "Тестовый самосвал", "plate": "Т001ТТ-0",
        "capacity": 20.0, "type": "tipper",
    })
    start_module.user_data[uid] = {"driver_name": "Тестовый водитель"}

    start_module.handle_car_selection(make_callback(uid, "select_car_test_tipper"))

    assert start_module.user_data[uid]["trailer_info"] == "-"
    assert "путевого" in bot_calls.edits[-1]["text"]
    assert bot_calls.by_chat[-1] == (uid, start_module.get_waybill_number)


def test_confirm_tipper_car_skips_trailer_step(bot_calls, start_module):
    uid = 115
    start_module.user_data[uid] = {
        "car_model": "Тестовый самосвал", "car_plate": "Т001ТТ-0",
        "car_type": "tipper",
    }

    start_module.handle_confirm_car_yes(make_callback(uid, "confirm_car_yes"))

    assert start_module.user_data[uid]["trailer_info"] == "-"
    assert "путевого" in bot_calls.edits[-1]["text"]
    assert bot_calls.by_chat[-1] == (uid, start_module.get_waybill_number)


def test_platform_car_asks_trailer(bot_calls, start_module, monkeypatch):
    from database import CARS

    uid = 116
    monkeypatch.setitem(CARS, "test_platform", {
        "model": "Тестовая площадка", "plate": "Т002ТТ-0",
        "capacity": 20.0, "type": "platform",
    })
    start_module.user_data[uid] = {"driver_name": "Тестовый водитель"}

    start_module.handle_car_selection(make_callback(uid, "select_car_test_platform"))

    assert "Есть прицеп?" in bot_calls.edits[-1]["text"]
    assert "trailer_none" in _callback_data(bot_calls.edits[-1]["reply_markup"])
    assert not any(fn is start_module.get_waybill_number for _, fn in bot_calls.by_chat)


def test_edit_menu_hides_trailer_for_tipper(bot_calls, summary_module):
    uid = 117
    summary_module.user_data[uid] = {"car_type": "tipper"}

    summary_module.edit_order(make_callback(uid, "edit_order"))

    assert "edit_trailer" not in _callback_data(bot_calls.edits[-1]["reply_markup"])


def test_edit_menu_shows_trailer_for_platform(bot_calls, summary_module):
    uid = 118
    summary_module.user_data[uid] = {"car_type": "platform"}

    summary_module.edit_order(make_callback(uid, "edit_order"))

    assert "edit_trailer" in _callback_data(bot_calls.edits[-1]["reply_markup"])


def test_edit_trailer_denied_for_tipper(bot_calls, summary_module):
    uid = 119
    summary_module.user_data[uid] = {"car_type": "tipper"}

    summary_module.edit_trailer(make_callback(uid, "edit_trailer"))

    assert bot_calls.answers[-1][0][1] == "Для самосвала прицеп не выбирается."


def test_repeat_tipper_clears_old_trailer(bot_calls, start_module, monkeypatch):
    uid = 120
    monkeypatch.setitem(start_module.last_orders, uid, {
        "car_type": "tipper", "trailer_info": "СТАРЫЙ-ПРИЦЕП",
        "car_id": "", "cargos": [],
    })
    start_module.user_data[uid] = {}

    start_module.repeat_last_order(make_callback(uid, "repeat_last_order"))

    assert start_module.user_data[uid]["trailer_info"] == "-"
    assert "edit_trailer" not in _callback_data(bot_calls.edits[-1]["reply_markup"])


def test_new_trailer_registration_asks_only_for_number(bot_calls):
    import driver_reg

    uid = 113
    driver_reg.user_data[uid] = {"reg_driver": {"name": "Тестовый водитель"}}

    driver_reg.reg_driver_trailer_new(make_callback(uid, "reg_trailer_new"))

    assert "номер" in bot_calls.edits[-1]["text"]
    assert "марк" not in bot_calls.edits[-1]["text"].lower()
    assert bot_calls.by_chat[-1] == (uid, driver_reg.reg_new_trailer_plate)


def test_edit_cargo_name_updates_cargo(bot_calls, summary_module):
    uid = 121
    summary_module.user_data[uid] = {
        "cargos": [{"cargo_name": "Старое", "cargo_qty": "10",
                    "quantity": "10"}],
        "editing": True,
    }

    summary_module.start_edit_cargo_name(
        make_callback(uid, "edit_cargo_name_0"))

    assert summary_module.user_data[uid]["editing_cargo_idx"] == 0

    summary_module.save_edit_cargo_name(
        make_message(uid, "Грунт 2-й категории"))

    assert summary_module.user_data[uid]["cargos"][0]["cargo_name"] == \
        "Грунт 2-й категории"
    assert "editing_cargo_idx" not in summary_module.user_data[uid]


def test_cargo_edit_card_has_name_button(bot_calls, summary_module):
    uid = 122
    summary_module.user_data[uid] = {
        "cargos": [{"cargo_name": "Грунт", "cargo_qty": "10"}]}

    summary_module.show_cargo_edit_card(
        make_callback(uid, "edit_cargo_0"))

    callbacks = [button.callback_data
                 for row in bot_calls.edits[-1]["reply_markup"].keyboard
                 for button in row]
    assert "edit_cargo_name_0" in callbacks


def test_select_company_initializes_missing_user_data(bot_calls, start_module):
    from database import COMPANIES

    uid = 123
    start_module.user_data.pop(uid, None)
    comp_id = next(iter(COMPANIES))

    start_module.select_company(
        make_callback(uid, f"select_company_{comp_id}"))

    assert start_module.user_data[uid]["company_id"] == comp_id
