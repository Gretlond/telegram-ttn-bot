from types import SimpleNamespace

import master_edit


def _callback(uid=1, data="medit_cargo_429_0"):
    return SimpleNamespace(
        id="callback",
        data=data,
        message=SimpleNamespace(
            chat=SimpleNamespace(id=uid),
            message_id=5,
        ),
    )


def test_cargo_card_shows_fields_and_actions(monkeypatch):
    edits = []
    monkeypatch.setattr(master_edit.orders_db, "get_cargos", lambda order_id: [{
        "cargo_name": "Грунт 2-й категории на расстояние до 1 км",
        "unit": "тн", "quantity": "22", "cargo_qty": "22",
        "trips": "1", "places": "нав.", "price": "", "vat_rate": "",
    }])
    monkeypatch.setattr(master_edit, "safe_edit_message_text",
                        lambda **kwargs: edits.append(kwargs))

    master_edit.show_master_cargo_card(1, 429, 0, message_id=5)

    text = edits[-1]["text"]
    callbacks = [b.callback_data for row in edits[-1]["reply_markup"].keyboard
                 for b in row]
    assert "Грунт 2-й категории" in text
    assert "medit_cargo_name_429_0" in callbacks
    assert "medit_cargo_mass_429_0" in callbacks
    assert "medit_cargo_del_429_0" in callbacks
    assert "calc_cargo_429_0" in callbacks


def test_save_cargo_name_updates_json(monkeypatch):
    cargos = [{
        "cargo_name": "Старое название", "unit": "тн",
        "cargo_qty": "22", "quantity": "22",
    }]
    saved = []
    monkeypatch.setattr(master_edit.orders_db, "get_cargos",
                        lambda order_id: cargos)
    monkeypatch.setattr(
        master_edit.orders_db, "save_cargos",
        lambda order_id, items, actor_id=None: saved.append((order_id, items)))
    monkeypatch.setattr(master_edit.orders_db, "recalculate_order_totals",
                        lambda order_id: None)
    monkeypatch.setattr(master_edit, "rebuild_word_from_order",
                        lambda order_id: None)
    monkeypatch.setattr(master_edit.bot, "send_message",
                        lambda *args, **kwargs: None)
    master_edit.master_edit_state.clear()
    master_edit.master_edit_state[1] = {
        "order_id": 429, "cargo_index": 0, "action": "cargo_name"}

    master_edit.save_master_cargo_name(SimpleNamespace(
        chat=SimpleNamespace(id=1), text="Грунт 2-й категории"))

    assert saved
    assert saved[0][0] == 429
    assert saved[0][1][0]["cargo_name"] == "Грунт 2-й категории"
    assert 1 not in master_edit.master_edit_state


def test_delete_last_cargo_denied(monkeypatch):
    answers = []
    monkeypatch.setattr(master_edit.orders_db, "get_cargos",
                        lambda order_id: [{"cargo_name": "Грунт"}])
    monkeypatch.setattr(master_edit.bot, "answer_callback_query",
                        lambda *args, **kwargs: answers.append((args, kwargs)))

    master_edit.medit_cargo_delete(_callback(data="medit_cargo_del_429_0"))

    assert "Нельзя удалить единственный груз" in answers[-1][0][1]


def test_master_edit_waybill_rejects_menu_button(monkeypatch):
    sent = []
    updates = []
    monkeypatch.setattr(master_edit.bot, "send_message",
                        lambda *args, **kwargs: sent.append(args))
    monkeypatch.setattr(master_edit.bot, "register_next_step_handler",
                        lambda *args, **kwargs: None)
    monkeypatch.setattr(master_edit.orders_db, "update_order_field",
                        lambda *args, **kwargs: updates.append((args, kwargs)))

    master_edit.master_edit_state.clear()
    master_edit.master_edit_state[1] = {
        "order_id": 457, "field": "waybill"}

    master_edit.save_medit_field(SimpleNamespace(
        chat=SimpleNamespace(id=1), text="🚛 Я водитель"))

    assert updates == []
    assert 1 in master_edit.master_edit_state
    assert any("номер путевого" in str(args[1]) for args in sent)


def test_delete_cargo_removes_item(monkeypatch):
    cargos = [{"cargo_name": "Грунт"}, {"cargo_name": "Песок"}]
    saved = []
    monkeypatch.setattr(master_edit.orders_db, "get_cargos",
                        lambda order_id: cargos)
    monkeypatch.setattr(
        master_edit.orders_db, "save_cargos",
        lambda order_id, items, actor_id=None: saved.append((order_id, items)))
    monkeypatch.setattr(master_edit.orders_db, "recalculate_order_totals",
                        lambda order_id: None)
    monkeypatch.setattr(master_edit, "rebuild_word_from_order",
                        lambda order_id: None)
    monkeypatch.setattr(master_edit.bot, "answer_callback_query",
                        lambda *args, **kwargs: None)
    monkeypatch.setattr(master_edit, "show_master_cargos_menu",
                        lambda *args, **kwargs: None)

    master_edit.medit_cargo_delete(_callback(data="medit_cargo_del_429_0"))

    assert saved
    assert [c["cargo_name"] for c in saved[0][1]] == ["Песок"]


def test_cargo_name_picker_shows_type_menu(monkeypatch):
    edits = []
    monkeypatch.setattr(master_edit.orders_db, "get_order",
                        lambda order_id: {"id": order_id, "car_plate": "T-1"})
    monkeypatch.setattr(master_edit.orders_db, "get_cargos",
                        lambda order_id: [{"cargo_name": "Старое"}])
    monkeypatch.setattr(master_edit, "CARS",
                        {"c1": {"plate": "T-1", "type": "tipper"}})
    monkeypatch.setattr(master_edit, "CARGO_TYPES", {
        "sand": {"name": "Песок", "subcategories": {},
                 "has_distance": False},
    })
    monkeypatch.setattr(master_edit.bot, "answer_callback_query",
                        lambda *args, **kwargs: None)
    monkeypatch.setattr(master_edit, "safe_edit_message_text",
                        lambda **kwargs: edits.append(kwargs))

    master_edit.medit_cargo_name_router(
        _callback(data="medit_cargo_name_429_0"))

    text = edits[-1]["text"]
    callbacks = [b.callback_data for row in edits[-1]["reply_markup"].keyboard
                 for b in row]
    assert "Выберите тип груза" in text
    assert "medit_cname_type_429_0::sand" in callbacks
    assert "medit_cname_manual_429_0" in callbacks


def test_cargo_name_picker_sets_simple_cargo(monkeypatch):
    cargos = [{"cargo_name": "Старое"}]
    saved = []
    monkeypatch.setattr(master_edit, "CARGO_TYPES", {
        "sand": {"name": "Песок", "subcategories": {},
                 "has_distance": False},
    })
    monkeypatch.setattr(master_edit.orders_db, "get_cargos",
                        lambda order_id: cargos)
    monkeypatch.setattr(master_edit, "_save_master_cargos",
                        lambda uid, oid, items: saved.append((uid, oid, items)))
    monkeypatch.setattr(master_edit, "show_master_cargo_card",
                        lambda *args, **kwargs: None)
    master_edit.master_edit_state.clear()

    master_edit.medit_cname_type(
        _callback(data="medit_cname_type_429_0::sand"))

    assert saved
    assert saved[0][2][0]["cargo_name"] == "Песок"


def test_cargo_name_picker_offers_no_distance(monkeypatch):
    cargos = [{"cargo_name": "Старое"}]
    edits = []
    saved = []
    monkeypatch.setattr(master_edit, "CARGO_TYPES", {
        "ground": {
            "name": "Грунт",
            "has_distance": True,
            "subcategories": {
                "g2": {"name": "Грунт 2-й категории",
                       "has_distance": True},
            },
        },
    })
    monkeypatch.setattr(master_edit, "CARGO_DISTANCES",
                        {"d1": "на расстояние до 1 км"})
    monkeypatch.setattr(master_edit.orders_db, "get_cargos",
                        lambda order_id: cargos)
    monkeypatch.setattr(master_edit, "safe_edit_message_text",
                        lambda **kwargs: edits.append(kwargs))
    monkeypatch.setattr(master_edit, "_save_master_cargos",
                        lambda uid, oid, items: saved.append((uid, oid, items)))
    monkeypatch.setattr(master_edit, "show_master_cargo_card",
                        lambda *args, **kwargs: None)
    master_edit.master_edit_state.clear()

    master_edit.medit_cname_sub(
        _callback(data="medit_cname_sub_429_0::ground::g2"))

    callbacks = [b.callback_data for row in edits[-1]["reply_markup"].keyboard
                 for b in row]
    assert "medit_cname_dist_429_0::none" in callbacks

    master_edit.medit_cname_dist(
        _callback(data="medit_cname_dist_429_0::none"))

    assert saved
    assert saved[0][2][0]["cargo_name"] == "Грунт 2-й категории"
