"""
Заглушка: первичный отбор по ключевым словам делается в tenders_service (filter_pipeline).
Парсеры оставляем «широкими», чтобы не дублировать логику с БД.
"""


class KeywordFilter:
    def __init__(self, black_list=None, white_list=None):
        self.black_list = list(black_list or [])
        self.white_list = list(white_list or [])

    def check(self, tender_data: dict) -> bool:
        return True
