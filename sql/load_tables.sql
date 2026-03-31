INSERT INTO dbo.dim_user
(
    user_id,
    display_name,
    country,
    product,
    profile_url
)
SELECT DISTINCT
    ru.user_id,
    ru.display_name,
    ru.country,
    ru.product,
    ru.profile_url
FROM dbo.raw_user ru
WHERE ru.user_id IS NOT NULL;
GO

INSERT INTO dbo.dim_artist
(
    artist_id,
    artist_name,
    artist_url,
    image_url
)
SELECT DISTINCT
    rta.artist_id,
    rta.artist_name,
    rta.artist_url,
    rta.image_url
FROM dbo.raw_top_artists rta
WHERE rta.artist_id IS NOT NULL
  AND NOT EXISTS
  (
      SELECT 1
      FROM dbo.dim_artist da
      WHERE da.artist_id = rta.artist_id
  );
GO

INSERT INTO dbo.dim_artist
(
    artist_id,
    artist_name,
    artist_url,
    image_url
)
SELECT DISTINCT
    rt.artist_id,
    rt.artist_name,
    NULL AS artist_url,
    NULL AS image_url
FROM dbo.raw_tracks rt
WHERE rt.artist_id IS NOT NULL
  AND NOT EXISTS
  (
      SELECT 1
      FROM dbo.dim_artist da
      WHERE da.artist_id = rt.artist_id
  );
GO

INSERT INTO dbo.dim_album
(
    album_id,
    album_name,
    album_release_date_raw,
    album_release_date,
    album_release_year,
    album_total_tracks,
    album_type
)
SELECT DISTINCT
    rt.album_id,
    rt.album_name,
    rt.album_release_date,
    CASE
        WHEN LEN(rt.album_release_date) = 10
             THEN TRY_CONVERT(DATE, rt.album_release_date)
        ELSE NULL
    END AS album_release_date,
    CASE
        WHEN LEN(rt.album_release_date) >= 4
             THEN TRY_CONVERT(SMALLINT, LEFT(rt.album_release_date, 4))
        ELSE NULL
    END AS album_release_year,
    rt.album_total_tracks,
    rt.album_type
FROM dbo.raw_tracks rt
WHERE rt.album_id IS NOT NULL;
GO

INSERT INTO dbo.dim_track
(
    track_id,
    track_name,
    track_number,
    disc_number,
    duration_ms,
    is_explicit,
    is_local,
    is_playable,
    isrc,
    external_url,
    album_id,
    primary_artist_id,
    artist_count
)
SELECT DISTINCT
    rt.track_id,
    rt.track_name,
    rt.track_number,
    rt.disc_number,
    rt.duration_ms,
    CAST(ISNULL(rt.explicit, 0) AS BIT) AS is_explicit,
    CAST(ISNULL(rt.is_local, 0) AS BIT) AS is_local,
    CAST(ISNULL(rt.is_playable, 0) AS BIT) AS is_playable,
    rt.isrc,
    rt.external_url,
    rt.album_id,
    rt.artist_id,
    rt.artist_count
FROM dbo.raw_tracks rt
WHERE rt.track_id IS NOT NULL;
GO

INSERT INTO dbo.bridge_track_artist
(
    track_id,
    artist_id,
    artist_position
)
SELECT DISTINCT
    rt.track_id,
    rt.artist_id,
    1 AS artist_position
FROM dbo.raw_tracks rt
WHERE rt.track_id IS NOT NULL
  AND rt.artist_id IS NOT NULL
  AND NOT EXISTS
  (
      SELECT 1
      FROM dbo.bridge_track_artist bta
      WHERE bta.track_id = rt.track_id
        AND bta.artist_id = rt.artist_id
  );
GO


;WITH ArtistIds AS
(
    SELECT
        rt.track_id,
        CAST(j.[key] AS INT) + 1 AS artist_position,
        LTRIM(RTRIM(j.[value])) AS artist_id
    FROM dbo.raw_tracks rt
    CROSS APPLY OPENJSON
    (
        '["' + REPLACE(REPLACE(ISNULL(rt.all_artist_ids, ''), '"', '\"'), ',', '","') + '"]'
    ) j
    WHERE rt.track_id IS NOT NULL
      AND ISNULL(rt.all_artist_ids, '') <> ''
),
ArtistNames AS
(
    SELECT
        rt.track_id,
        CAST(j.[key] AS INT) + 1 AS artist_position,
        LTRIM(RTRIM(j.[value])) AS artist_name
    FROM dbo.raw_tracks rt
    CROSS APPLY OPENJSON
    (
        '["' + REPLACE(REPLACE(ISNULL(rt.all_artist_names, ''), '"', '\"'), ',', '","') + '"]'
    ) j
    WHERE rt.track_id IS NOT NULL
      AND ISNULL(rt.all_artist_names, '') <> ''
)
INSERT INTO dbo.dim_artist
(
    artist_id,
    artist_name,
    artist_url,
    image_url
)
SELECT DISTINCT
    ai.artist_id,
    an.artist_name,
    NULL AS artist_url,
    NULL AS image_url
FROM ArtistIds ai
LEFT JOIN ArtistNames an
    ON ai.track_id = an.track_id
   AND ai.artist_position = an.artist_position
WHERE ai.artist_id IS NOT NULL
  AND ai.artist_id <> ''
  AND NOT EXISTS
  (
      SELECT 1
      FROM dbo.dim_artist da
      WHERE da.artist_id = ai.artist_id
  );
GO

;WITH ArtistIds AS
(
    SELECT
        rt.track_id,
        CAST(j.[key] AS INT) + 1 AS artist_position,
        LTRIM(RTRIM(j.[value])) AS artist_id
    FROM dbo.raw_tracks rt
    CROSS APPLY OPENJSON
    (
        '["' + REPLACE(REPLACE(ISNULL(rt.all_artist_ids, ''), '"', '\"'), ',', '","') + '"]'
    ) j
    WHERE rt.track_id IS NOT NULL
      AND ISNULL(rt.all_artist_ids, '') <> ''
)
INSERT INTO dbo.bridge_track_artist
(
    track_id,
    artist_id,
    artist_position
)
SELECT DISTINCT
    ai.track_id,
    ai.artist_id,
    ai.artist_position
FROM ArtistIds ai
WHERE ai.artist_id IS NOT NULL
  AND ai.artist_id <> ''
  AND NOT EXISTS
  (
      SELECT 1
      FROM dbo.bridge_track_artist bta
      WHERE bta.track_id = ai.track_id
        AND bta.artist_id = ai.artist_id
  );
GO

INSERT INTO dbo.fact_user_track_preference
(
    user_id,
    track_id,
    saved_flag,
    top_long_term_flag,
    top_medium_term_flag,
    top_short_term_flag,
    preference_score
)
SELECT
    ru.user_id,
    rt.track_id,
    CAST(ISNULL(rt.saved, 0) AS BIT) AS saved_flag,
    CAST(ISNULL(rt.top_long_term, 0) AS BIT) AS top_long_term_flag,
    CAST(ISNULL(rt.top_medium_term, 0) AS BIT) AS top_medium_term_flag,
    CAST(ISNULL(rt.top_short_term, 0) AS BIT) AS top_short_term_flag,
      (CASE WHEN ISNULL(rt.saved, 0) = 1 THEN 3 ELSE 0 END)
    + (CASE WHEN ISNULL(rt.top_long_term, 0) = 1 THEN 3 ELSE 0 END)
    + (CASE WHEN ISNULL(rt.top_medium_term, 0) = 1 THEN 2 ELSE 0 END)
    + (CASE WHEN ISNULL(rt.top_short_term, 0) = 1 THEN 1 ELSE 0 END) AS preference_score
FROM dbo.raw_tracks rt
CROSS JOIN dbo.raw_user ru
WHERE rt.track_id IS NOT NULL
  AND ru.user_id IS NOT NULL;
GO

INSERT INTO dbo.fact_user_top_artist
(
    user_id,
    artist_id,
    time_range,
    artist_url,
    image_url
)
SELECT DISTINCT
    ru.user_id,
    rta.artist_id,
    rta.time_range,
    rta.artist_url,
    rta.image_url
FROM dbo.raw_top_artists rta
CROSS JOIN dbo.raw_user ru
WHERE rta.artist_id IS NOT NULL
  AND ru.user_id IS NOT NULL
  AND rta.time_range IN ('long_term', 'medium_term', 'short_term');
GO