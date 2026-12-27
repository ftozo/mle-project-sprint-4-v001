import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from itertools import zip_longest
from typing import List

N_RECS = 10          # сколько рекомендаций возвращаем
N_OFFLINE = 50       # сколько персональных рекомендаций держим на пользователя
N_LAST_TRACKS = 3    # по скольким последним трекам онлайн-истории ищем похожие

app = FastAPI()

personal_recs = pd.read_parquet(
    "recommendations.parquet", columns=["user_id", "item_id", "rank"], filters=[("rank", "<=", N_OFFLINE)]
).rename(columns={'item_id': 'track_id'})
# в top_popular.parquet один и тот же топ повторён для каждого пользователя, оставляем его один раз
top_popular = pd.read_parquet("top_popular.parquet", columns=["recommended_track_id"])
top_popular_list = top_popular['recommended_track_id'].drop_duplicates().tolist()
similar_tracks = pd.read_parquet("similar.parquet")

# Отсортированный индекс вместо словаря списков: быстрый поиск и в разы меньше памяти
user2rec = personal_recs.sort_values(['user_id', 'rank']).set_index('user_id')['track_id']
item2item_recs = similar_tracks.sort_values(['track_id', 'rank']).set_index('track_id')['similar_track_id']
del personal_recs, top_popular, similar_tracks


def get_by_key(series, key):
    """Все значения для ключа в порядке rank, пустой список, если ключа нет."""
    return series.loc[key:key].tolist()


def alternate(lists):
    """Берёт элементы списков по очереди: первые элементы всех списков, затем вторые и так далее."""
    return [x for group in zip_longest(*lists) for x in group if x is not None]


def get_mixed_recs(user_id, user_history):
    # Офлайн: персональные рекомендации, а если их нет — топ популярных
    offline = get_by_key(user2rec, user_id) or top_popular_list
    # Онлайн: похожие на последние треки истории, самый свежий трек первым
    last_tracks = user_history[::-1][:N_LAST_TRACKS]
    online = alternate([get_by_key(item2item_recs, track) for track in last_tracks])

    seen = set(user_history)
    online = [rec for rec in dict.fromkeys(online) if rec not in seen]
    offline = [rec for rec in offline if rec not in seen]

    # Чередуем онлайн и офлайн, в конце добираем популярными, если не хватило
    mix = dict.fromkeys(alternate([online, offline]))
    mix.update(dict.fromkeys(rec for rec in top_popular_list if rec not in seen))
    return list(mix)[:N_RECS]


@app.get("/recommend")
def recommend(
    user_id: int = Query(...),
    user_history: List[int] = Query([], alias='history')
):
    recs = get_mixed_recs(user_id, user_history)
    if not recs:
        raise HTTPException(status_code=404, detail="no recommendations available")
    return {"user_id": user_id, "recommendations": recs}
