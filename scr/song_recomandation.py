SPOTIPY_CLIENT_ID=''
SPOTIPY_CLIENT_SECRET=''
SPOTIPY_REDIRECT_URI=''

import pandas as pd
import spotipy
from spotipy.oauth2 import SpotifyPKCE

SCOPES = "user-library-read user-top-read user-read-private"

sp = spotipy.Spotify(
    auth_manager=SpotifyPKCE(
        client_id=SPOTIPY_CLIENT_ID,
        redirect_uri=SPOTIPY_REDIRECT_URI,
        scope=SCOPES,
        open_browser=True,
    )
)

me = sp.current_user()
print("Logged in as:", me.get("display_name"), "| user_id:", me.get("id"))


def get_all_saved_tracks(sp_client, page_limit=50):
    all_items = []
    offset = 0

    while True:
        response = sp_client.current_user_saved_tracks(limit=page_limit, offset=offset)
        items = response.get("items", [])
        if not items:
            break

        all_items.extend(items)
        offset += len(items)

        total = response.get("total")
        print(f"Fetched saved tracks: {len(all_items)} / {total}")

        if len(items) < page_limit:
            break

    return all_items


def extract_tracks(items, source):
    rows = []

    for item in items:
        track = item["track"] if isinstance(item, dict) and "track" in item else item
        if not track:
            continue

        album = track.get("album", {})
        artists = track.get("artists", [])
        first_artist = artists[0] if artists else {}

        all_artist_ids = [a.get("id") for a in artists if a.get("id")]
        all_artist_names = [a.get("name") for a in artists if a.get("name")]

        rows.append({
            "source": source,
            "track_id": track.get("id"),
            "track_name": track.get("name"),
            "track_number": track.get("track_number"),
            "disc_number": track.get("disc_number"),
            "duration_ms": track.get("duration_ms"),
            "explicit": track.get("explicit"),
            "is_local": track.get("is_local"),
            "is_playable": track.get("is_playable"),
            "isrc": (track.get("external_ids") or {}).get("isrc"),
            "external_url": (track.get("external_urls") or {}).get("spotify"),

            "album_id": album.get("id"),
            "album_name": album.get("name"),
            "album_release_date": album.get("release_date"),
            "album_total_tracks": album.get("total_tracks"),
            "album_type": album.get("album_type"),

            "artist_id": first_artist.get("id"),
            "artist_name": first_artist.get("name"),
            "artist_count": len(artists),
            "all_artist_ids": ",".join(all_artist_ids),
            "all_artist_names": ",".join(all_artist_names),
        })

    return rows


def extract_top_artists(items, time_range):
    rows = []

    for artist in items:
        images = artist.get("images", [])
        image_url = images[0]["url"] if images else None

        rows.append({
            "artist_id": artist.get("id"),
            "artist_name": artist.get("name"),
            "time_range": time_range,
            "artist_url": (artist.get("external_urls") or {}).get("spotify"),
            "image_url": image_url,
        })

    return rows


saved_items = get_all_saved_tracks(sp)

top_tracks_short = sp.current_user_top_tracks(limit=50, time_range="short_term")
top_tracks_medium = sp.current_user_top_tracks(limit=50, time_range="medium_term")
top_tracks_long = sp.current_user_top_tracks(limit=50, time_range="long_term")

top_artists_short = sp.current_user_top_artists(limit=50, time_range="short_term")
top_artists_medium = sp.current_user_top_artists(limit=50, time_range="medium_term")
top_artists_long = sp.current_user_top_artists(limit=50, time_range="long_term")

saved_rows = extract_tracks(saved_items, "saved")
short_rows = extract_tracks(top_tracks_short.get("items", []), "top_short_term")
medium_rows = extract_tracks(top_tracks_medium.get("items", []), "top_medium_term")
long_rows = extract_tracks(top_tracks_long.get("items", []), "top_long_term")

tracks_df = pd.DataFrame(saved_rows + short_rows + medium_rows + long_rows)

if not tracks_df.empty:
    source_flags = pd.crosstab(tracks_df["track_id"], tracks_df["source"]).reset_index()

    base_tracks_df = (
        tracks_df.drop(columns=["source"])
        .drop_duplicates(subset=["track_id"])
        .reset_index(drop=True)
    )

    tracks_final_df = base_tracks_df.merge(source_flags, on="track_id", how="left")
else:
    tracks_final_df = pd.DataFrame()

artists_rows = (
    extract_top_artists(top_artists_short.get("items", []), "short_term")
    + extract_top_artists(top_artists_medium.get("items", []), "medium_term")
    + extract_top_artists(top_artists_long.get("items", []), "long_term")
)

top_artists_df = pd.DataFrame(artists_rows)

user_df = pd.DataFrame([{
    "user_id": me.get("id"),
    "display_name": me.get("display_name"),
    "country": me.get("country"),
    "product": me.get("product"),
    "profile_url": (me.get("external_urls") or {}).get("spotify"),
}])

tracks_final_df.to_csv("spotify_tracks_clean.csv", index=False)
top_artists_df.to_csv("spotify_top_artists_clean.csv", index=False)
user_df.to_csv("spotify_user.csv", index=False)

print("Saved files:")
print("- spotify_tracks_clean.csv")
print("- spotify_top_artists_clean.csv")
print("- spotify_user.csv")