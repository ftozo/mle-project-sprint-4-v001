import logging

import pandas as pd
import requests

BASE_URL = "http://127.0.0.1:8000/recommend"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(message)s",
    handlers=[logging.StreamHandler(), logging.FileHandler("test_service.log", mode="w", encoding="utf-8")],
)
logging.getLogger("urllib3").setLevel(logging.WARNING)
log = logging.info

# Подбираем пользователей по файлам, чтобы тест точно проверял нужный случай
top_popular = pd.read_parquet("top_popular.parquet")
top_tracks = top_popular["recommended_track_id"].drop_duplicates().tolist()
users_with_recs = pd.read_parquet("recommendations.parquet", columns=["user_id"])["user_id"]
all_users = top_popular["user_id"].drop_duplicates()

COLD_USER = int(all_users[~all_users.isin(users_with_recs)].iloc[0])
WARM_USER = int(users_with_recs.iloc[0])
HISTORY = top_tracks[:2]


def get_recs(user_id, history=()):
    r = requests.get(BASE_URL, params={"user_id": user_id, "history": list(history)}, timeout=30)
    assert r.status_code == 200, f"код ответа {r.status_code}: {r.text}"
    recs = r.json()["recommendations"]
    assert len(recs) == 10, "должно быть 10 рекомендаций"
    assert len(set(recs)) == len(recs), "рекомендации повторяются"
    assert not set(recs) & set(history), "рекомендован трек из истории"
    return recs


def test_cold():
    recs = get_recs(COLD_USER)  # нет персональных
    log(f"Без персональных рекомендаций, user_id={COLD_USER}: {recs}")
    assert recs == top_tracks[:10], "ожидался топ популярных"


def test_warm_no_history():
    recs = get_recs(WARM_USER)  # есть персональные, нет онлайн-истории
    log(f"С персональными, без онлайн-истории, user_id={WARM_USER}: {recs}")
    assert recs != top_tracks[:10], "ожидались персональные рекомендации, а не топ популярных"


def test_warm_with_history():
    offline = get_recs(WARM_USER)
    recs = get_recs(WARM_USER, HISTORY)  # есть персональные + онлайн-история
    log(f"С персональными и онлайн-историей {HISTORY}, user_id={WARM_USER}: {recs}")
    common = set(recs) & set(offline)
    assert common, "в выдаче нет офлайн-рекомендаций"
    assert set(recs) - set(offline), "онлайн-история не повлияла на выдачу"


if __name__ == "__main__":
    failed = 0
    for test in [test_cold, test_warm_no_history, test_warm_with_history]:
        try:
            test()
            log(f"{test.__name__}: OK")
        except (AssertionError, requests.RequestException) as e:
            failed += 1
            log(f"{test.__name__}: ОШИБКА — {e}")
    log("Все тесты пройдены" if not failed else f"Тестов с ошибкой: {failed}")
    raise SystemExit(failed > 0)
