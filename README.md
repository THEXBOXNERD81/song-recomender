# Spotify Single-User Implicit Recommendation Pipeline

## Overview

This project builds a **single-user Spotify recommendation pipeline** using a mix of:

- **Spotify API extraction** in Python
- **Azure SQL / SQL Server staging and dimensional modeling**
- **Python-based recommendation ranking and evaluation**

The repository collects a Spotify user's saved tracks, top tracks, top artists, and user profile data, stores the extracted data as CSV files, loads that data into SQL tables, models it into analytical tables, and then generates recommendations from the modeled data.

The recommendation setup is **implicit-feedback based**. Instead of explicit ratings, the project infers user preference from signals such as:

- whether a track is saved
- whether it appears in short-, medium-, or long-term top tracks
- whether its artists appear in the user's top artists

The codebase is built for **one Spotify user at a time**, not for a multi-user recommendation platform.

---

## Problem Statement

Spotify exposes strong behavioral signals such as saved tracks and top listening history, but those signals are not stored as explicit ratings. This project addresses the following problem:

> Given a single user's Spotify library and listening-history-derived signals, how can we build a structured dataset and rank tracks that are likely to match the user's preferences?

This is an **implicit recommendation problem** because the input behavior indicates preference indirectly. The project does not use explicit likes/dislikes or star ratings. Instead, it derives preference strength from observed Spotify data and uses that to rank tracks.

---

## Project Structure

```text
.
├── data/
│   ├── spotify_top_artists_clean.csv
│   ├── spotify_tracks_clean.csv
│   └── spotify_user.csv
├── scr/
│   ├── database_connect.py
│   ├── song_recomandation.py
│   └── spotify_rec_ml.py
└── sql/
    ├── create_schema.sql
    ├── create_tables.sql
    └── load_tables.sql
```

Notes:

- The source folder is named **`scr/`** in the repository.
- The extraction script is named **`song_recomandation.py`**.
- The recommendation pipeline script is **`spotify_rec_ml.py`**.

---

## How the Pipeline Works

The project follows this overall flow:

1. **Authenticate against Spotify**
2. **Extract user-level Spotify data**
3. **Write extracted data to CSV**
4. **Upload raw CSV data into SQL raw tables**
5. **Build relational analytical tables in SQL**
6. **Read modeled tables back into Python**
7. **Engineer recommendation features**
8. **Score, evaluate, and rank tracks**

### 1) Spotify data extraction

`scr/song_recomandation.py` authenticates with Spotify using `spotipy` and `SpotifyPKCE`.

It pulls:

- the current user profile via `current_user()`
- all saved tracks via `current_user_saved_tracks()`
- top tracks for:
  - `short_term`
  - `medium_term`
  - `long_term`
- top artists for:
  - `short_term`
  - `medium_term`
  - `long_term`

The script then normalizes those responses into flat row-based structures.

### 2) CSV output

The extraction script writes three CSV files:

- `spotify_tracks_clean.csv`
- `spotify_top_artists_clean.csv`
- `spotify_user.csv`

These become the project's portable raw data layer.

### 3) Raw data loading into SQL

`scr/database_connect.py` connects to SQL Server / Azure SQL through SQLAlchemy + `pyodbc`, reads the CSV files with pandas, and uploads them as raw tables:

- `raw_user`
- `raw_tracks`
- `raw_top_artists`

It uses `to_sql(..., if_exists="replace")`, so the raw tables are overwritten each time the script is run.

### 4) SQL modeling

The SQL scripts create a structured schema around the raw data.

- `sql/create_schema.sql`
- `sql/create_tables.sql`
- `sql/load_tables.sql`

The modeled design separates users, artists, albums, tracks, track-artist relationships, and user preference facts.

### 5) Recommendation dataset assembly

`scr/spotify_rec_ml.py` reads the modeled SQL tables and joins them into recommendation-ready pandas DataFrames.

It loads:

- users
- track preferences
- track-artist bridge data
- user top artists

### 6) Feature engineering and scoring

The recommendation script builds:

- an **artist affinity score** from top-artist windows
- a **content feature matrix** from track metadata
- a **hybrid final score** that combines:
  - artist affinity
  - content similarity

### 7) Evaluation

The script evaluates the ranker using repeated random splits over the user's positive items with ranking metrics:

- Precision@K
- Recall@K
- Hit Rate@K
- NDCG@K
- MAP@K

### 8) Final recommendations

After evaluation, the script fits on all strong positive items and returns the top-ranked candidate tracks, optionally excluding tracks already in the strongest preference bucket.

---

## Data Sources and Data Flow

### Source data collected from Spotify

From the code in `scr/song_recomandation.py`, the project collects:

#### User data
From `current_user()`:

- `user_id`
- `display_name`
- `country`
- `product`
- `profile_url`

#### Track data
From saved tracks and top tracks:

- track metadata
- album metadata
- primary artist metadata
- all contributing artist IDs and names
- source membership flags:
  - saved
  - top_short_term
  - top_medium_term
  - top_long_term

#### Top artist data
From top artists across time windows:

- `artist_id`
- `artist_name`
- `time_range`
- `artist_url`
- `image_url`

### Data flow across the project

#### Raw extract layer
The CSV files in `data/` store extracted Spotify data in a flat format.

#### Raw SQL layer
`database_connect.py` uploads those CSVs into raw SQL tables:

- `raw_user`
- `raw_tracks`
- `raw_top_artists`

#### Modeled SQL layer
`load_tables.sql` transforms raw tables into dimension, bridge, and fact tables.

#### Model-ready Python layer
`spotify_rec_ml.py` queries the modeled SQL tables and builds a feature matrix for ranking.

---

## Database Design

The SQL scripts implement a small dimensional model for analytics and recommendation preparation.

### Schema script

`sql/create_schema.sql` contains:

```sql
CREATE SCHEMA dbo;
```

In SQL Server, `dbo` is normally the default schema already, so this script is likely intended as an initialization step but may not be necessary in many environments.

### Raw tables expected by the load process

The SQL load script expects these raw tables to exist:

- `dbo.raw_user`
- `dbo.raw_tracks`
- `dbo.raw_top_artists`

These are populated by `scr/database_connect.py`.

### Dimension tables

#### `dbo.dim_user`
Stores one Spotify user profile.

Purpose:
- keeps user-level attributes separate from track-level data

#### `dbo.dim_artist`
Stores artist entities from both:
- top artist extracts
- track artist fields

Purpose:
- central artist reference table for both preferences and track relationships

#### `dbo.dim_album`
Stores album-level metadata including:

- raw release date text
- parsed date
- release year
- album type
- total tracks

Purpose:
- preserves album metadata in structured form for downstream joins and features

#### `dbo.dim_track`
Stores track-level attributes including:

- track metadata
- playback flags
- album foreign key
- primary artist foreign key
- artist count

Purpose:
- canonical track table used by the preference fact table and recommendation queries

### Bridge table

#### `dbo.bridge_track_artist`
Stores many-to-many track-to-artist relationships with `artist_position`.

Purpose:

- preserves all artists attached to a track, not just the primary artist
- supports artist-based scoring across collaborations and multi-artist tracks

The load script reconstructs this by splitting the comma-separated `all_artist_ids` and `all_artist_names` fields from the raw track file using `OPENJSON`.

### Fact tables

#### `dbo.fact_user_track_preference`
Stores one row per `(user_id, track_id)` with:

- `saved_flag`
- `top_long_term_flag`
- `top_medium_term_flag`
- `top_short_term_flag`
- `preference_score`

The SQL script computes `preference_score` as:

- `+3` if saved
- `+3` if in long-term top tracks
- `+2` if in medium-term top tracks
- `+1` if in short-term top tracks

Purpose:

- converts multiple implicit signals into one track-level preference strength

#### `dbo.fact_user_top_artist`
Stores the user's top artists by time window.

Purpose:

- preserves artist preference signals separately from track-level preference signals

---

## Recommendation Logic / Machine Learning Approach

The recommendation logic is implemented in `scr/spotify_rec_ml.py`.

### 1) Data loading

The script reads the modeled SQL tables using four SQL queries:

- `SQL_USERS`
- `SQL_TRACK_PREFERENCES`
- `SQL_TRACK_ARTISTS`
- `SQL_TOP_ARTISTS`

There is also a `load_from_csv(...)` fallback that rebuilds a similar modeled structure directly from the extracted CSV files.

### 2) Validation and cleanup

The pipeline validates required columns and ensures the input data is not empty.

Then it:

- removes duplicate keys
- standardizes booleans
- coerces numeric fields
- parses album dates
- fills missing categorical values
- reconstructs all-artist lists per track from the bridge table

### 3) Artist affinity

`build_artist_affinity(...)` turns top-artist windows into a weighted artist score:

- `short_term` → `3.0`
- `medium_term` → `2.0`
- `long_term` → `1.0`

Then `attach_track_artist_affinity(...)` assigns each track an `artist_affinity_score` by summing the affinity scores of all artists on that track.

This means a track gets a higher score if it contains artists that appear in the user's top artist lists, especially in the more recent windows.

### 4) Content feature matrix

`build_feature_matrix(...)` creates a sparse item-feature matrix using:

#### Numeric features
- `duration_ms`
- `track_number`
- `disc_number`
- `album_total_tracks`
- `album_release_year`
- `artist_count`
- `is_explicit`
- `is_local`
- `is_playable`

These are scaled with `StandardScaler(with_mean=False)`.

#### Categorical features
- `album_type`

This is encoded with `OneHotEncoder`.

#### Multi-label artist features
- `all_artist_ids_list`

This is encoded with `MultiLabelBinarizer(sparse_output=True)`.

The final matrix is assembled with `scipy.sparse.hstack(...)`.

### 5) Relevance definition for evaluation

`mark_relevance(...)` defines a track as relevant when:

- `preference_score >= 5`

This is not used as a formal supervised label in a classic train/test classification setting. Instead, it defines the strong positives used for ranking evaluation and final profile construction.

### 6) Ranking model

The project uses a **hybrid ranking approach**.

#### Content score
`compute_content_profile_scores(...)`:

- averages the feature vectors of training positive tracks
- computes cosine similarity between every track and that average profile
- min-max scales the result

#### Artist score
The track's artist-affinity score is also min-max scaled.

#### Final score
`compute_final_scores(...)` calculates:

```text
final_score = (artist_score_scaled * 100) + content_score_scaled
```

This makes artist affinity the dominant signal, while content similarity acts as a secondary tie-breaker.

That weighting is explicitly described in the code comments.

### 7) Evaluation method

`evaluate_ranker(...)` uses `ShuffleSplit` over the set of relevant tracks.

For each split:

- some strong positives are used to build the user profile
- held-out strong positives become the test positives
- training positives are excluded from candidate ranking
- top-K ranking quality is measured

This is a reasonable offline evaluation strategy for the current codebase because:

- there is only one user
- there are no timestamps suitable for a temporal split
- the task is ranking-focused

### 8) Final recommendation generation

`generate_recommendations(...)` fits on all strong positives and ranks remaining tracks.

By default it excludes tracks where `is_relevant == 1`, which avoids recommending tracks already in the strongest known preference bucket.

The final output includes fields such as:

- track name
- artist
- album
- preference score
- artist affinity score
- scaled artist/content scores
- final score
- external Spotify URL

---

## Why These Steps Exist

This project separates extraction, storage, transformation, and recommendation for practical reasons.

### Why extract Spotify data into CSVs first
The Spotify API returns nested JSON-like objects. Writing CSV snapshots makes the data:

- easier to inspect
- portable across environments
- reusable without re-calling the API every time

### Why upload raw data into SQL
SQL is used here as a structured persistence and transformation layer.

That helps with:

- normalizing repeated artist/album/track data
- computing reusable analytical facts such as `preference_score`
- keeping track, artist, and album entities separate
- making downstream joins clearer and more stable

### Why use dimension and fact tables
Even for one user, the relational model adds useful structure:

- dimensions hold descriptive entities
- bridge tables preserve many-to-many artist relationships
- facts store user-to-track and user-to-artist preference events

This makes the recommendation step easier because the Python code can query a cleaner, modeled dataset instead of re-parsing raw CSV columns every time.

### Why use implicit preference scoring
The project does not have explicit ratings. The available signals are behavioral, so the SQL layer combines them into a weighted `preference_score`.

That gives the recommendation code a practical summary of how strong each track's observed preference signal is.

### Why artist affinity is emphasized
For a single-user Spotify profile, artist preference is often a stronger signal than weak metadata fields such as album type or track number. The code reflects that by making artist affinity dominate the final score and using content similarity as a secondary signal.

### Why use a hybrid approach instead of pure collaborative filtering
This repository contains data for one user and no user-user interaction matrix. That makes collaborative filtering across users unsupported by the available files. A content/artist hybrid is a practical fit for the current dataset.

---

## Setup / Requirements

The repository does not include a dependency file, so the requirements below are inferred from the imports in the Python scripts.

### Python packages

- `pandas`
- `numpy`
- `scipy`
- `sqlalchemy`
- `pyodbc`
- `scikit-learn`
- `spotipy`

### Database / system requirements

- SQL Server or Azure SQL Database
- ODBC Driver 18 for SQL Server

### Authentication and secrets

The codebase contains hard-coded connection and Spotify application settings in the scripts. Those values should **not** be kept in source control in a real project.

Use environment variables or a secure secret manager for:

- Spotify client credentials
- redirect URI configuration
- SQL Server / Azure SQL credentials

---

## How to Run

The exact runtime order below is based on the files in the repository.

### 1) Install dependencies

Best-effort example:

```bash
pip install pandas numpy scipy sqlalchemy pyodbc scikit-learn spotipy
```

Also ensure:

- SQL Server / Azure SQL is reachable
- ODBC Driver 18 for SQL Server is installed

### 2) Configure credentials securely

Before running:

- update the Spotify app settings used by `scr/song_recomandation.py`
- update the SQL connection settings used by:
  - `scr/database_connect.py`
  - `scr/spotify_rec_ml.py`

Do not hard-code real secrets in the repository.

### 3) Extract Spotify data

Run:

```bash
python scr/song_recomandation.py
```

Expected behavior:

- opens Spotify PKCE authentication flow
- fetches current user data
- fetches saved tracks
- fetches top tracks and top artists
- writes:
  - `spotify_tracks_clean.csv`
  - `spotify_top_artists_clean.csv`
  - `spotify_user.csv`

Important note:
- the script writes those files to the current working directory, so you may need to run it from the intended data/output location or move the files afterward

### 4) Upload raw CSV data to SQL

Run:

```bash
python scr/database_connect.py
```

Expected behavior:

- tests the SQL connection
- reads the three CSV files
- uploads them as:
  - `raw_user`
  - `raw_tracks`
  - `raw_top_artists`

Important note:
- the script reads `spotify_user.csv`, `spotify_tracks_clean.csv`, and `spotify_top_artists_clean.csv` from the current working directory

### 5) Create the SQL tables

Run the SQL scripts against the target database in this order:

```sql
sql/create_schema.sql
sql/create_tables.sql
sql/load_tables.sql
```

This will create and populate the dimension, bridge, and fact tables used by the recommendation script.

### 6) Run the recommendation pipeline

Run:

```bash
python scr/spotify_rec_ml.py
```

Expected behavior:

- loads modeled data from SQL
- validates and prepares the data
- builds artist affinity and content features
- evaluates the ranker
- prints:
  - evaluation summary
  - top recommendations

### CSV fallback
`spotify_rec_ml.py` includes a `load_from_csv(...)` helper, but the `__main__` block currently calls `load_sql_data(engine)` rather than the CSV fallback. In the repository as provided, the main execution path expects the SQL tables to exist.

---

## Outputs

Based on the files and scripts, the project produces the following outputs.

### CSV files
Created by `scr/song_recomandation.py`:

- `spotify_tracks_clean.csv`
- `spotify_top_artists_clean.csv`
- `spotify_user.csv`

### Raw SQL tables
Uploaded by `scr/database_connect.py`:

- `raw_user`
- `raw_tracks`
- `raw_top_artists`

### Modeled SQL tables
Created and populated by the SQL scripts:

- `dbo.dim_user`
- `dbo.dim_artist`
- `dbo.dim_album`
- `dbo.dim_track`
- `dbo.bridge_track_artist`
- `dbo.fact_user_track_preference`
- `dbo.fact_user_top_artist`

### Python outputs
Printed by `scr/spotify_rec_ml.py`:

- evaluation summary metrics
- top recommendation table

The recommendation script also returns an in-memory dictionary containing:

- cleaned user data
- cleaned track data
- track-artist data
- top-artist data
- artist affinity table
- evaluation-by-split DataFrame
- evaluation summary
- recommendations DataFrame

---

## Limitations

These limitations are visible from the current repository.

### Single-user scope
The project models one Spotify user only. There is no multi-user interaction matrix or collaborative filtering across users.

### Implicit signals only
The recommendation logic depends on saved-track and top-track/top-artist behavior. There are no explicit ratings or dislikes.

### Candidate set is limited to extracted tracks
The ranking script scores tracks present in the extracted dataset. It does not fetch or search a broader Spotify catalog for new items.

### No production orchestration
The repository contains standalone scripts, not a packaged application or scheduled pipeline.

### Hard-coded configuration
The scripts currently contain hard-coded connection and application settings. This should be replaced with secure configuration management.

### File path fragility
The Python scripts read and write CSVs using plain file names rather than repository-relative paths, so execution location matters.

### SQL schema script may be environment-specific
`CREATE SCHEMA dbo;` may fail or be unnecessary depending on the SQL Server environment, since `dbo` often already exists.

### Evaluation is offline and synthetic
The ranking evaluation uses repeated random holdout over strong positives. It is useful for local experimentation, but it is not the same as online recommendation performance.

### No packaged dependency list
There is no `requirements.txt` or environment specification file in the repository.

### No persistence of recommendation results
The final recommendations are printed to the console; they are not written back to SQL or exported to a file by the provided code.

---

## Future Improvements

Reasonable next steps for this repository would be:

- move secrets and connection settings to environment variables
- add a `requirements.txt` or `pyproject.toml`
- make file paths repository-relative instead of relying on the current working directory
- add SQL scripts for raw table creation if a fully SQL-managed setup is desired
- persist recommendation outputs to a CSV or database table
- add command-line arguments for top-N, evaluation K, and connection settings
- improve candidate generation beyond the extracted track set
- incorporate richer Spotify features if available, such as audio features or genres
- add temporal evaluation if timestamped listening data becomes available
- package the pipeline into reproducible steps with clearer entry points

--- 

## Summary

This repository implements a grounded end-to-end recommendation workflow for **one Spotify user**:

1. extract Spotify profile, track, and artist data
2. save it as CSV
3. upload the raw data into SQL
4. model it into structured analytical tables
5. compute implicit preference strength
6. rank tracks using artist affinity plus content similarity
7. evaluate and print recommendations

It is best understood as a **single-user implicit recommendation prototype** with a clear separation between extraction, relational modeling, and ranking logic.
