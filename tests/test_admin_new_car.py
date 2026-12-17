from types import SimpleNamespace

import admin_menu


class FakeBot:
    def __init__(self):
        self.callbacks = []
        self.messages = []
        self.sent = []
        self.edits = []
        self.answers = []

    def callback_query_handler(self, func=None, **kwargs):
        def decorator(handler):
            self.callbacks.append((func, handler))
            return handler
        return decorator

    def message_handler(self, func=None, **kwargs):
        def decorator(handler):
            self.messages.append((func, handler))
            return handler
        return decorator

    def answer_callback_query(self, *args, **kwargs):
        self.answers.append((args, kwargs))

    def send_message(self, *args, **kwargs):
        self.sent.append((args, kwargs))
        return SimpleNamespace(message_id=100)

    def edit_message_text(self, *args, **kwargs):
        self.edits.append((args, kwargs))

    def delete_message(self, *args, **kwargs):
        return True


def _callback(data, uid=857845097):
    return SimpleNamespace(
        id="cb",
        data=data,
        from_user=SimpleNamespace(id=uid),
        message=SimpleNamespace(chat=SimpleNamespace(id=uid), message_id=10),
    )


def _message(uid, text):
    return SimpleNamespace(
        chat=SimpleNamespace(id=uid), text=text, message_id=11)


def _find(handlers, update):
    for filter_func, handler in handlers:
        try:
            matched = filter_func(update) if callable(filter_func) else False
        except Exception:
            matched = False
        if matched:
            return handler
    raise AssertionError(f"Обработчик не найден для {update}")


def test_admin_can_add_car_from_driver_car_menu(monkeypatch):
    b = FakeBot()
    drivers = {
        "drv_1": {"name": "Тестовый Водитель", "car_id": "car_1",
                  "company_id": "comp_1"},
    }
    cars = {
        "car_1": {"model": "Старая", "plate": "AA 1111-1",
                  "capacity": 20.0, "type": "tipper"},
    }
    companies = {"comp_1": {"name": "МПМК-167"}}
    created = []
    updates = []

    def fake_add_car(model, plate, capacity, car_type):
        cars["car_new"] = {
            "model": model, "plate": plate, "capacity": capacity,
            "type": car_type,
        }
        created.append(("car_new", model, plate, capacity, car_type))
        return "car_new"

    def fake_update_driver(driver_id, **fields):
        updates.append((driver_id, fields))
        drivers[driver_id].update(fields)
        return True

    monkeypatch.setattr(admin_menu.database, "DRIVERS", drivers)
    monkeypatch.setattr(admin_menu.database, "CARS", cars)
    monkeypatch.setattr(admin_menu.database, "COMPANIES", companies)
    monkeypatch.setattr(admin_menu.database, "add_car", fake_add_car)
    monkeypatch.setattr(admin_menu.database, "update_driver", fake_update_driver)
    monkeypatch.setattr(admin_menu.database, "add_driver",
                        lambda *args, **kwargs: "drv_new")

    admin_menu.register(b, {}, lambda: None, 857845097)

    # Открываем выбор машины у водителя.
    _find(b.callbacks, _callback("adm_editfld|drv|drv_1|car"))(
        _callback("adm_editfld|drv|drv_1|car"))
    markup = b.sent[-1][1]["reply_markup"]
    callbacks = [button.callback_data
                 for row in markup.keyboard for button in row]
    assert "adm_newcar|drv_1" in callbacks

    # Нажимаем «Добавить новую машину» и проходим ввод.
    _find(b.callbacks, _callback("adm_newcar|drv_1"))(
        _callback("adm_newcar|drv_1"))
    for text in ("МАЗ ТЕСТ", "АБ 1234-5", "20"):
        _find(b.messages, _message(857845097, text))(
            _message(857845097, text))

    type_call = _callback("car_type_tipper")
    _find(b.callbacks, type_call)(type_call)

    assert created == [("car_new", "МАЗ ТЕСТ", "АБ 1234-5", 20.0, "tipper")]
    assert updates == [("drv_1", {"car_id": "car_new"})]
    assert drivers["drv_1"]["car_id"] == "car_new"
