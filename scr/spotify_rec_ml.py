import numpy as np
import pandas as pd

from scipy import sparse

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

from sklearn.model_selection import ShuffleSplit
from sklearn.preprocessing import StandardScaler, OneHotEncoder, MultiLabelBinarizer
from sklearn.metrics.pairwise import cosine_similarity


# ============================================================
# 1. DATABASE CONNECTION
# ============================================================

def build_engine(
    server: str,
    database: str,
    username: str,
    password: str,
    driver: str = "ODBC Driver 18 for SQL Server",
):
    """
    Build a SQLAlchemy engine for Azure SQL Database.

    Notes:
    - Fill in the server/database/username/password placeholders from your secure source.
    - Do NOT hard-code real credentials in source control.
    - SQLAlchemy's SQL Server dialect typically uses an ODBC backend in the runtime.
    """
    odbc_connect = (
        f"DRIVER={{{driver}}};"
        f"SERVER=tcp:{server},1433;"
        f"DATABASE={database};"
        f"UID={username};"
        f"PWD={password};"
        "Encrypt=yes;"
        "TrustServerCertificate=no;"
        "Connection Timeout=30;"
    )

    connection_url = URL.create(
        "mssql+pyodbc",
        query={"odbc_connect": odbc_connect}
    )

    engine = create_engine(connection_url, future=True)
    return engine


# Example placeholders:
AZURE_SQL_SERVER = ""       # e.g. myserver.database.windows.net
AZURE_SQL_DATABASE = ""
AZURE_SQL_USERNAME = ""
AZURE_SQL_PASSWORD = ''


# Uncomment when real credentials are available:
engine = build_engine(
    server=AZURE_SQL_SERVER,
    database=AZURE_SQL_DATABASE,
    username=AZURE_SQL_USERNAME,
    password=AZURE_SQL_PASSWORD,
)


# ============================================================
# 2. SQL QUERIES
# ============================================================

SQL_USERS = """
SELECT
    u.user_id,
    u.display_name,
    u.country,
    u.product,
    u.profile_url
FROM dbo.dim_user AS u;
"""

SQL_TRACK_PREFERENCES = """
SELECT
    f.user_id,
    f.track_id,
    f.saved_flag,
    f.top_long_term_flag,
    f.top_medium_term_flag,
    f.top_short_term_flag,
    f.preference_score,

    t.track_name,
    t.track_number,
    t.disc_number,
    t.duration_ms,
    t.is_explicit,
    t.is_local,
    t.is_playable,
    t.isrc,
    t.external_url,
    t.album_id,
    t.primary_artist_id,
    t.artist_count,

    a.album_name,
    a.album_release_date,
    a.album_release_year,
    a.album_total_tracks,
    a.album_type,

    pa.artist_name AS primary_artist_name
FROM dbo.fact_user_track_preference AS f
INNER JOIN dbo.dim_track AS t
    ON f.track_id = t.track_id
LEFT JOIN dbo.dim_album AS a
    ON t.album_id = a.album_id
LEFT JOIN dbo.dim_artist AS pa
    ON t.primary_artist_id = pa.artist_id;
"""

SQL_TRACK_ARTISTS = """
SELECT
    b.track_id,
    b.artist_id,
    b.artist_position,
    a.artist_name
FROM dbo.bridge_track_artist AS b
LEFT JOIN dbo.dim_artist AS a
    ON b.artist_id = a.artist_id;
"""

SQL_TOP_ARTISTS = """
SELECT
    f.user_id,
    f.artist_id,
    f.time_range,
    a.artist_name
FROM dbo.fact_user_top_artist AS f
LEFT JOIN dbo.dim_artist AS a
    ON f.artist_id = a.artist_id;
"""


# ============================================================
# 3. DATA LOADING
# ============================================================

def load_sql_data(engine):
    with engine.connect() as conn:
        users_df = pd.read_sql(text(SQL_USERS), conn)
        tracks_df = pd.read_sql(text(SQL_TRACK_PREFERENCES), conn)
        track_artists_df = pd.read_sql(text(SQL_TRACK_ARTISTS), conn)
        top_artists_df = pd.read_sql(text(SQL_TOP_ARTISTS), conn)

    return users_df, tracks_df, track_artists_df, top_artists_df


# ------------------------------------------------------------
# OPTIONAL: Local CSV fallback for development/testing
# ------------------------------------------------------------
def load_from_csv(
    user_csv_path: str,
    tracks_csv_path: str,
    top_artists_csv_path: str
):
    """
    Local fallback using the supplied extracted CSV files.
    This mirrors the dimensional model as closely as possible.
    """
    users_df = pd.read_csv(user_csv_path)
    raw_tracks_df = pd.read_csv(tracks_csv_path)
    raw_top_artists_df = pd.read_csv(top_artists_csv_path)

    # Rebuild the modeled track preference table from the raw extract.
    tracks_df = raw_tracks_df.copy()

    # Standardize booleans
    for col in ["saved", "top_long_term", "top_medium_term", "top_short_term",
                "explicit", "is_local", "is_playable"]:
        if col in tracks_df.columns:
            tracks_df[col] = (
                tracks_df[col]
                .fillna(0)
                .astype(int)
            )

    # Recreate the same preference score logic used in load_tables.sql
    tracks_df["preference_score"] = (
        3 * tracks_df["saved"]
        + 3 * tracks_df["top_long_term"]
        + 2 * tracks_df["top_medium_term"]
        + 1 * tracks_df["top_short_term"]
    )

    tracks_df = tracks_df.rename(columns={
        "saved": "saved_flag",
        "top_long_term": "top_long_term_flag",
        "top_medium_term": "top_medium_term_flag",
        "top_short_term": "top_short_term_flag",
        "explicit": "is_explicit",
        "artist_id": "primary_artist_id",
        "artist_name": "primary_artist_name",
        "album_release_date": "album_release_date"
    })

    # Album year reconstruction
    tracks_df["album_release_date"] = pd.to_datetime(
        tracks_df["album_release_date"], errors="coerce"
    )
    tracks_df["album_release_year"] = tracks_df["album_release_date"].dt.year

    # Track-artist bridge reconstruction
    bridge_rows = []
    for _, row in raw_tracks_df.iterrows():
        artist_ids = []
        artist_names = []

        if pd.notna(row.get("all_artist_ids")):
            artist_ids = [x.strip() for x in str(row["all_artist_ids"]).split(",") if x.strip()]
        if pd.notna(row.get("all_artist_names")):
            artist_names = [x.strip() for x in str(row["all_artist_names"]).split(",") if x.strip()]

        for pos, artist_id in enumerate(artist_ids, start=1):
            artist_name = artist_names[pos - 1] if pos - 1 < len(artist_names) else None
            bridge_rows.append({
                "track_id": row["track_id"],
                "artist_id": artist_id,
                "artist_position": pos,
                "artist_name": artist_name
            })

    track_artists_df = pd.DataFrame(bridge_rows)
    top_artists_df = raw_top_artists_df.copy()

    return users_df, tracks_df, track_artists_df, top_artists_df


# ============================================================
# 4. VALIDATION
# ============================================================

def require_columns(df: pd.DataFrame, required_cols, df_name: str):
    missing = [c for c in required_cols if c not in df.columns]
    if missing:
        raise ValueError(f"{df_name} is missing required columns: {missing}")


def validate_data(users_df, tracks_df, track_artists_df, top_artists_df):
    require_columns(users_df, ["user_id"], "users_df")

    require_columns(
        tracks_df,
        [
            "user_id", "track_id", "preference_score",
            "saved_flag", "top_long_term_flag", "top_medium_term_flag", "top_short_term_flag",
            "track_name", "duration_ms", "album_type",
            "primary_artist_id", "artist_count"
        ],
        "tracks_df"
    )

    require_columns(
        track_artists_df,
        ["track_id", "artist_id", "artist_position"],
        "track_artists_df"
    )

    require_columns(
        top_artists_df,
        ["user_id", "artist_id", "time_range"],
        "top_artists_df"
    )

    if users_df.empty:
        raise ValueError("No users found.")
    if tracks_df.empty:
        raise ValueError("No track preference rows found.")
    if track_artists_df.empty:
        raise ValueError("No track-artist rows found.")
    if top_artists_df.empty:
        raise ValueError("No top-artist rows found.")


# ============================================================
# 5. CLEANING AND FEATURE PREP
# ============================================================

def clean_and_prepare(users_df, tracks_df, track_artists_df, top_artists_df):
    # Drop duplicate primary keys if any
    tracks_df = tracks_df.drop_duplicates(subset=["user_id", "track_id"]).copy()
    track_artists_df = track_artists_df.drop_duplicates(
        subset=["track_id", "artist_id", "artist_position"]
    ).copy()
    top_artists_df = top_artists_df.drop_duplicates(
        subset=["user_id", "artist_id", "time_range"]
    ).copy()

    # Standardize booleans
    bool_cols = [
        "saved_flag", "top_long_term_flag", "top_medium_term_flag",
        "top_short_term_flag", "is_explicit", "is_local", "is_playable"
    ]
    for col in bool_cols:
        if col in tracks_df.columns:
            tracks_df[col] = (
                pd.to_numeric(tracks_df[col], errors="coerce")
                .fillna(0)
                .clip(0, 1)
                .astype(int)
            )

    # Numeric cleanup
    numeric_cols = [
        "track_number", "disc_number", "duration_ms",
        "artist_count", "album_total_tracks", "album_release_year",
        "preference_score"
    ]
    for col in numeric_cols:
        if col in tracks_df.columns:
            tracks_df[col] = pd.to_numeric(tracks_df[col], errors="coerce")

    # Date handling
    if "album_release_date" in tracks_df.columns:
        tracks_df["album_release_date"] = pd.to_datetime(
            tracks_df["album_release_date"], errors="coerce"
        )

    if "album_release_year" not in tracks_df.columns:
        tracks_df["album_release_year"] = tracks_df["album_release_date"].dt.year

    # Fill text categories
    if "album_type" in tracks_df.columns:
        tracks_df["album_type"] = tracks_df["album_type"].fillna("unknown").astype(str)

    if "primary_artist_name" in tracks_df.columns:
        tracks_df["primary_artist_name"] = tracks_df["primary_artist_name"].fillna("unknown").astype(str)

    # Collapse all artists per track into list columns
    all_artists = (
        track_artists_df
        .sort_values(["track_id", "artist_position"])
        .groupby("track_id")
        .agg({
            "artist_id": lambda s: list(pd.Series(s).dropna().astype(str)),
            "artist_name": lambda s: list(pd.Series(s).dropna().astype(str))
        })
        .reset_index()
        .rename(columns={
            "artist_id": "all_artist_ids_list",
            "artist_name": "all_artist_names_list"
        })
    )

    tracks_df = tracks_df.merge(all_artists, on="track_id", how="left")

    tracks_df["all_artist_ids_list"] = tracks_df["all_artist_ids_list"].apply(
        lambda x: x if isinstance(x, list) else []
    )
    tracks_df["all_artist_names_list"] = tracks_df["all_artist_names_list"].apply(
        lambda x: x if isinstance(x, list) else []
    )

    # Remove invalid track ids
    tracks_df = tracks_df[tracks_df["track_id"].notna()].copy()

    # If user_id is missing from local fallback, add it from the one user row
    if "user_id" not in tracks_df.columns or tracks_df["user_id"].isna().all():
        user_id = users_df["user_id"].iloc[0]
        tracks_df["user_id"] = user_id

    return users_df, tracks_df, track_artists_df, top_artists_df


# ============================================================
# 6. ARTIST AFFINITY
# ============================================================

def build_artist_affinity(top_artists_df: pd.DataFrame) -> pd.DataFrame:
    """
    Convert top-artist windows into a weighted affinity score per artist.
    """
    time_range_weights = {
        "short_term": 3.0,
        "medium_term": 2.0,
        "long_term": 1.0
    }

    ta = top_artists_df.copy()
    ta["time_weight"] = ta["time_range"].map(time_range_weights).fillna(0.0)

    artist_affinity = (
        ta.groupby("artist_id", as_index=False)["time_weight"]
        .sum()
        .rename(columns={"time_weight": "artist_affinity_score"})
    )

    return artist_affinity


def attach_track_artist_affinity(tracks_df: pd.DataFrame, artist_affinity_df: pd.DataFrame):
    affinity_map = dict(
        zip(artist_affinity_df["artist_id"], artist_affinity_df["artist_affinity_score"])
    )

    def score_track(artist_ids):
        if not isinstance(artist_ids, list):
            return 0.0
        return float(sum(affinity_map.get(aid, 0.0) for aid in artist_ids))

    tracks_df = tracks_df.copy()
    tracks_df["artist_affinity_score"] = tracks_df["all_artist_ids_list"].apply(score_track)
    return tracks_df


# ============================================================
# 7. FEATURE MATRIX
# ============================================================

def build_feature_matrix(tracks_df: pd.DataFrame):
    """
    Build a sparse item feature matrix for content-based scoring.
    """
    df = tracks_df.copy()

    numeric_cols = [
        "duration_ms",
        "track_number",
        "disc_number",
        "album_total_tracks",
        "album_release_year",
        "artist_count",
        "is_explicit",
        "is_local",
        "is_playable"
    ]

    for col in numeric_cols:
        if col not in df.columns:
            df[col] = 0

    df[numeric_cols] = df[numeric_cols].fillna(0)

    # Scale numeric features because cosine similarity is sensitive to magnitude.
    # Without scaling, duration_ms and year would dominate.
    scaler = StandardScaler(with_mean=False)
    X_num = scaler.fit_transform(df[numeric_cols])

    # Low-cardinality categorical feature
    if "album_type" not in df.columns:
        df["album_type"] = "unknown"

    album_encoder = OneHotEncoder(handle_unknown="ignore", sparse_output=True)
    X_album_type = album_encoder.fit_transform(df[["album_type"]])

    # Multi-artist sparse encoding
    mlb = MultiLabelBinarizer(sparse_output=True)
    X_artists = mlb.fit_transform(df["all_artist_ids_list"])

    # Final sparse feature matrix
    X = sparse.hstack([X_num, X_album_type, X_artists], format="csr")

    return X


# ============================================================
# 8. RELEVANCE DEFINITION
# ============================================================

def mark_relevance(tracks_df: pd.DataFrame) -> pd.DataFrame:
    """
    Define held-out relevance for evaluation.

    Since this is implicit and single-user:
    - use stronger positive signals as 'relevant'
    - avoid treating all unseen items as true negatives in a classical sense
    """
    df = tracks_df.copy()

    # Stronger positives: score >= 5 means multiple positive signals
    df["is_relevant"] = (df["preference_score"] >= 5).astype(int)
    return df


# ============================================================
# 9. RANKING MODEL
# ============================================================

def minmax_scale_array(arr: np.ndarray) -> np.ndarray:
    arr = np.asarray(arr, dtype=float)
    arr_min = np.nanmin(arr)
    arr_max = np.nanmax(arr)
    if np.isclose(arr_max, arr_min):
        return np.zeros_like(arr, dtype=float)
    return (arr - arr_min) / (arr_max - arr_min)


def compute_content_profile_scores(X, train_positive_idx):
    """
    Content score = cosine similarity between each track and
    the average profile of training positive tracks.
    """
    if len(train_positive_idx) == 0:
        return np.zeros(X.shape[0], dtype=float)

    user_profile = np.asarray(X[train_positive_idx].mean(axis=0)).ravel().reshape(1, -1)
    scores = cosine_similarity(X, user_profile).ravel()
    return minmax_scale_array(scores)


def compute_final_scores(tracks_df, X, train_positive_idx):
    """
    Hybrid score:
    - artist affinity is the dominant signal
    - content similarity acts as a tie-breaker / secondary preference signal

    This is deliberate because the supplied metadata is relatively weak,
    while artist affinity is stronger and more reliable in this dataset.
    """
    content_scores = compute_content_profile_scores(X, train_positive_idx)
    artist_scores = minmax_scale_array(tracks_df["artist_affinity_score"].to_numpy())

    final_scores = (artist_scores * 100.0) + content_scores

    return final_scores, artist_scores, content_scores


# ============================================================
# 10. EVALUATION METRICS
# ============================================================

def precision_at_k(relevance_binary):
    relevance_binary = np.asarray(relevance_binary, dtype=int)
    if len(relevance_binary) == 0:
        return 0.0
    return float(relevance_binary.mean())


def recall_at_k(relevance_binary, total_relevant):
    relevance_binary = np.asarray(relevance_binary, dtype=int)
    if total_relevant == 0:
        return 0.0
    return float(relevance_binary.sum() / total_relevant)


def hit_rate_at_k(relevance_binary):
    relevance_binary = np.asarray(relevance_binary, dtype=int)
    return float(relevance_binary.sum() > 0)


def ndcg_at_k(relevance_binary):
    relevance_binary = np.asarray(relevance_binary, dtype=int)
    if len(relevance_binary) == 0:
        return 0.0

    dcg = 0.0
    for i, rel in enumerate(relevance_binary, start=1):
        if rel:
            dcg += 1.0 / np.log2(i + 1)

    ideal_count = int(relevance_binary.sum())
    if ideal_count == 0:
        return 0.0

    # Ideal ranking for that many hits within K
    ideal_dcg = 0.0
    for i in range(1, ideal_count + 1):
        ideal_dcg += 1.0 / np.log2(i + 1)

    return float(dcg / ideal_dcg) if ideal_dcg > 0 else 0.0


def map_at_k(relevance_binary, total_relevant, k):
    relevance_binary = np.asarray(relevance_binary, dtype=int)
    if total_relevant == 0:
        return 0.0

    hits = 0
    ap = 0.0
    for i, rel in enumerate(relevance_binary, start=1):
        if rel:
            hits += 1
            ap += hits / i

    denom = min(total_relevant, k)
    if denom == 0:
        return 0.0

    return float(ap / denom)


def evaluate_ranker(tracks_df, X, n_splits=50, test_size=0.30, k=10, random_state=42):
    """
    Repeated leave-some-positives-out evaluation.

    Why this is appropriate:
    - one user only
    - no timestamps for a true temporal split
    - recommendation is ranking-oriented
    """
    df = tracks_df.copy()
    positive_idx = np.where(df["is_relevant"].to_numpy() == 1)[0]

    if len(positive_idx) < 5:
        raise ValueError("Not enough relevant items for a meaningful ranking evaluation.")

    splitter = ShuffleSplit(
        n_splits=n_splits,
        test_size=test_size,
        random_state=random_state
    )

    rows = []

    for train_pos_relative, test_pos_relative in splitter.split(positive_idx):
        train_positive_idx = positive_idx[train_pos_relative]
        test_positive_idx = positive_idx[test_pos_relative]

        final_scores, artist_scores, content_scores = compute_final_scores(
            df, X, train_positive_idx
        )

        # Exclude training positives from recommendation candidates
        candidate_scores = final_scores.copy()
        candidate_scores[train_positive_idx] = -np.inf

        ranked_idx = np.argsort(-candidate_scores)
        top_k_idx = ranked_idx[:k]

        relevance_binary = np.isin(top_k_idx, test_positive_idx).astype(int)

        rows.append({
            "precision_at_k": precision_at_k(relevance_binary),
            "recall_at_k": recall_at_k(relevance_binary, total_relevant=len(test_positive_idx)),
            "hit_rate_at_k": hit_rate_at_k(relevance_binary),
            "ndcg_at_k": ndcg_at_k(relevance_binary),
            "map_at_k": map_at_k(relevance_binary, total_relevant=len(test_positive_idx), k=k)
        })

    results_df = pd.DataFrame(rows)
    return results_df, results_df.mean(numeric_only=True)


# ============================================================
# 11. FINAL FIT + RECOMMENDATIONS
# ============================================================

def generate_recommendations(tracks_df, X, top_n=10, exclude_already_strong=True):
    """
    Fit on all strong positives and rank the remaining candidate items.
    """
    df = tracks_df.copy()

    train_positive_idx = np.where(df["is_relevant"].to_numpy() == 1)[0]

    final_scores, artist_scores, content_scores = compute_final_scores(
        df, X, train_positive_idx
    )

    df["final_score"] = final_scores
    df["artist_score_scaled"] = artist_scores
    df["content_score_scaled"] = content_scores

    candidates = df.copy()

    # Practical exclusion:
    # do not recommend tracks already in the strongest preference bucket
    if exclude_already_strong:
        candidates = candidates[candidates["is_relevant"] == 0].copy()

    candidates = candidates.sort_values(
        ["final_score", "artist_affinity_score", "preference_score"],
        ascending=False
    )

    cols = [
        "track_id",
        "track_name",
        "primary_artist_name",
        "album_name",
        "album_release_year",
        "preference_score",
        "artist_affinity_score",
        "artist_score_scaled",
        "content_score_scaled",
        "final_score",
        "external_url"
    ]
    existing_cols = [c for c in cols if c in candidates.columns]

    return candidates[existing_cols].head(top_n)


# ============================================================
# 12. MAIN PIPELINE
# ============================================================

def run_recommender_from_sql(engine, k_eval=10, top_n=10):
    users_df, tracks_df, track_artists_df, top_artists_df = load_sql_data(engine)
    return run_recommender(users_df, tracks_df, track_artists_df, top_artists_df, k_eval, top_n)


def run_recommender(users_df, tracks_df, track_artists_df, top_artists_df, k_eval=10, top_n=10):
    validate_data(users_df, tracks_df, track_artists_df, top_artists_df)

    users_df, tracks_df, track_artists_df, top_artists_df = clean_and_prepare(
        users_df, tracks_df, track_artists_df, top_artists_df
    )

    artist_affinity_df = build_artist_affinity(top_artists_df)
    tracks_df = attach_track_artist_affinity(tracks_df, artist_affinity_df)

    tracks_df = mark_relevance(tracks_df)
    X = build_feature_matrix(tracks_df)

    split_results_df, avg_metrics = evaluate_ranker(
        tracks_df,
        X,
        n_splits=50,
        test_size=0.30,
        k=k_eval,
        random_state=42
    )

    recommendations_df = generate_recommendations(
        tracks_df,
        X,
        top_n=top_n,
        exclude_already_strong=True
    )

    return {
        "users_df": users_df,
        "tracks_df": tracks_df,
        "track_artists_df": track_artists_df,
        "top_artists_df": top_artists_df,
        "artist_affinity_df": artist_affinity_df,
        "evaluation_by_split": split_results_df,
        "evaluation_summary": avg_metrics,
        "recommendations": recommendations_df
    }


# ============================================================
# 13. EXAMPLE: RUN FROM LOCAL CSVs
# ============================================================

if __name__ == "__main__":
    # Local CSV fallback based on the supplied files
    users_df, tracks_df, track_artists_df, top_artists_df = load_sql_data(
        engine
    )

    outputs = run_recommender(
        users_df=users_df,
        tracks_df=tracks_df,
        track_artists_df=track_artists_df,
        top_artists_df=top_artists_df,
        k_eval=10,
        top_n=10
    )

    print("\n=== Evaluation summary ===")
    print(outputs["evaluation_summary"])

    print("\n=== Top recommendations ===")
    print(outputs["recommendations"].to_string(index=False))