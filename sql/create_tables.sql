CREATE TABLE dbo.dim_user
(
    user_id           NVARCHAR(100) NOT NULL,
    display_name      NVARCHAR(255) NULL,
    country           NVARCHAR(10)  NULL,
    product           NVARCHAR(50)  NULL,
    profile_url       NVARCHAR(500) NULL,
    CONSTRAINT PK_dim_user PRIMARY KEY (user_id)
);
GO

CREATE TABLE dbo.dim_artist
(
    artist_id         NVARCHAR(100) NOT NULL,
    artist_name       NVARCHAR(255) NULL,
    artist_url        NVARCHAR(500) NULL,
    image_url         NVARCHAR(1000) NULL,
    CONSTRAINT PK_dim_artist PRIMARY KEY (artist_id)
);
GO

CREATE TABLE dbo.dim_album
(
    album_id              NVARCHAR(100) NOT NULL,
    album_name            NVARCHAR(255) NULL,
    album_release_date_raw NVARCHAR(50) NULL,
    album_release_date    DATE NULL,
    album_release_year    SMALLINT NULL,
    album_total_tracks    INT NULL,
    album_type            NVARCHAR(50) NULL,
    CONSTRAINT PK_dim_album PRIMARY KEY (album_id)
);
GO

CREATE TABLE dbo.dim_track
(
    track_id            NVARCHAR(100) NOT NULL,
    track_name          NVARCHAR(255) NULL,
    track_number        INT NULL,
    disc_number         INT NULL,
    duration_ms         INT NULL,
    is_explicit            BIT NULL,
    is_local            BIT NULL,
    is_playable         BIT NULL,
    isrc                NVARCHAR(50) NULL,
    external_url        NVARCHAR(500) NULL,
    album_id            NVARCHAR(100) NULL,
    primary_artist_id   NVARCHAR(100) NULL,
    artist_count        INT NULL,
    CONSTRAINT PK_dim_track PRIMARY KEY (track_id),
    CONSTRAINT FK_dim_track_album
        FOREIGN KEY (album_id) REFERENCES dbo.dim_album(album_id),
    CONSTRAINT FK_dim_track_primary_artist
        FOREIGN KEY (primary_artist_id) REFERENCES dbo.dim_artist(artist_id)
);
GO

CREATE TABLE dbo.bridge_track_artist
(
    track_id        NVARCHAR(100) NOT NULL,
    artist_id       NVARCHAR(100) NOT NULL,
    artist_position INT NOT NULL,
    CONSTRAINT PK_bridge_track_artist PRIMARY KEY (track_id, artist_id),
    CONSTRAINT FK_bridge_track_artist_track
        FOREIGN KEY (track_id) REFERENCES dbo.dim_track(track_id),
    CONSTRAINT FK_bridge_track_artist_artist
        FOREIGN KEY (artist_id) REFERENCES dbo.dim_artist(artist_id)
);
GO

CREATE TABLE dbo.fact_user_track_preference
(
    user_id            NVARCHAR(100) NOT NULL,
    track_id           NVARCHAR(100) NOT NULL,
    saved_flag         BIT NOT NULL,
    top_long_term_flag BIT NOT NULL,
    top_medium_term_flag BIT NOT NULL,
    top_short_term_flag BIT NOT NULL,
    preference_score   INT NOT NULL,
    CONSTRAINT PK_fact_user_track_preference PRIMARY KEY (user_id, track_id),
    CONSTRAINT FK_fact_user_track_preference_user
        FOREIGN KEY (user_id) REFERENCES dbo.dim_user(user_id),
    CONSTRAINT FK_fact_user_track_preference_track
        FOREIGN KEY (track_id) REFERENCES dbo.dim_track(track_id)
);
GO

CREATE TABLE dbo.fact_user_top_artist
(
    user_id        NVARCHAR(100) NOT NULL,
    artist_id      NVARCHAR(100) NOT NULL,
    time_range     NVARCHAR(20)  NOT NULL,
    artist_url     NVARCHAR(500) NULL,
    image_url      NVARCHAR(1000) NULL,
    CONSTRAINT PK_fact_user_top_artist PRIMARY KEY (user_id, artist_id, time_range),
    CONSTRAINT FK_fact_user_top_artist_user
        FOREIGN KEY (user_id) REFERENCES dbo.dim_user(user_id),
    CONSTRAINT FK_fact_user_top_artist_artist
        FOREIGN KEY (artist_id) REFERENCES dbo.dim_artist(artist_id),
    CONSTRAINT CK_fact_user_top_artist_time_range
        CHECK (time_range IN ('long_term', 'medium_term', 'short_term'))
);
GO