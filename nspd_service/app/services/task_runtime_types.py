from __future__ import annotations

from dataclasses import dataclass


@dataclass
class RealEstateObject:
    cadastral_number: str
    object_type: str | None = None
    address: str | None = None
    area: float | None = None
    category: str | None = None
    permitted_use: str | None = None
    cadastral_value: float | None = None
    rights: str | None = None
    owner: str | None = None
    encumbrances: str | None = None
    status: str | None = None
    level: str | None = None
    purpose: str | None = None
    reg_date: str | None = None
    info_update_date: str | None = None
    old_cadastral_number: str | None = None
    cadastral_cost_date: str | None = None
    date_assigned: str | None = None
    engineering_communications: str | None = None
    form: str | None = None
    coordinates: dict | None = None
    error: str | None = None
    api_balance: float | None = None
    api_price: float | None = None
    map_image_path: str | None = None

    def has_error(self) -> bool:
        return bool(self.error)

    def is_land_plot(self) -> bool:
        return bool(self.object_type and "земель" in self.object_type.lower())

    def to_dict(self) -> dict:
        area_str = ""
        if self.area is not None:
            if self.area == int(self.area):
                area_str = str(int(self.area))
            else:
                area_str = f"{self.area:.2f}".replace(".", ",")

        cost_str = ""
        if self.cadastral_value is not None:
            cost_str = f"{self.cadastral_value:.2f}".replace(".", ",")

        return {
            "№": "",
            "Наименование": self.object_type or "",
            "Кадастровый номер": self.cadastral_number,
            "Адрес (местоположение)": self.address or "",
            "Общая площадь, кв. м": area_str,
            "Категория": self.category or "",
            "Разрешенное использование": self.permitted_use or "",
            "Кадастровая стоимость": cost_str,
            "Передаваемые права": self.rights or "",
            "Правообладатель (собственник)": self.owner or "",
            "Обременения (ограничения)": self.encumbrances or "Отсутствуют",
            "Этаж": self.level or "",
            "Статус объекта": self.status or "",
            "Назначение": self.purpose or "",
            "Дата регистрации права": self.reg_date or "",
            "Дата обновления информации": self.info_update_date or "",
            "Старый кадастровый номер": self.old_cadastral_number or "",
            "Дата кадастровой стоимости": self.cadastral_cost_date or "",
            "Карта": "",
        }
