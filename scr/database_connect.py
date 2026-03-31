import pandas as pd
from sqlalchemy import create_engine, text
from urllib.parse import quote_plus

server = ""
database = ""
username = ""
password = ''

odbc_str = (
    "DRIVER={ODBC Driver 18 for SQL Server};"
    f"SERVER=tcp:{server},1433;"
    f"DATABASE={database};"
    f"UID={username};"
    f"PWD={password};"
    "Encrypt=yes;"
    "TrustServerCertificate=no;"
    "Connection Timeout=30;"
)

connect_url = "mssql+pyodbc:///?odbc_connect=" + quote_plus(odbc_str)
engine = create_engine(connect_url)

with engine.connect() as conn:
    result = conn.execute(text("SELECT 1"))
    print("Connection test:", result.scalar())

user_df = pd.read_csv("spotify_user.csv")
tracks_df = pd.read_csv("spotify_tracks_clean.csv")
artists_df = pd.read_csv("spotify_top_artists_clean.csv")

user_df.to_sql("raw_user", engine, if_exists="replace", index=False)
tracks_df.to_sql("raw_tracks", engine, if_exists="replace", index=False)
artists_df.to_sql("raw_top_artists", engine, if_exists="replace", index=False)

print("Raw tables uploaded successfully.")