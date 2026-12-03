
import time
from pathlib import Path

import pandas as pd
import requests

# Configuration
INPUT = Path("spotify_tracks_2019_release_eligible.csv")
OUTPUT = Path("spotify_tracks_enriched.csv")

ENDPOINT = "https://open.spotify.com/oembed"
LIMIT = 100
DELAY = 1.0
MAX_RETRIES = 3

session = requests.Session()


def fetch_artwork(track_id):
    """Retrieve a thumbnail URL for a Spotify track."""

    track_url = f"https://open.spotify.com/track/{track_id}"

    for attempt in range(MAX_RETRIES):
        try:
            response = session.get(
                ENDPOINT,
                params={"url": track_url},
                timeout=15
            )

            if response.status_code == 429:
                try:
                    wait = int(
                        response.headers.get("Retry-After", 60)
                    )
                except ValueError:
                    wait = 60

                print(f"Rate limited. Waiting {wait}s.")
                time.sleep(wait)
                continue

            if response.status_code == 404:
                return None

            if response.status_code in (401, 403):
                raise PermissionError(
                    "Spotify denied access. Stop the pipeline."
                )

            response.raise_for_status()

            return response.json().get("thumbnail_url")

        except (requests.RequestException, ValueError) as e:
            print(f"Attempt {attempt + 1}: {e}")
            time.sleep(2 ** attempt)

    return None


def main():
    # Extract
    df = pd.read_csv(INPUT)

    if "album_image_url" not in df.columns:
        df["album_image_url"] = pd.Series(
            pd.NA, index=df.index, dtype="string"
        )

    df["spotify_url"] = (
        "https://open.spotify.com/track/"
        + df["track_id"].astype(str)
    )

    # Prioritize popular songs with missing artwork
    candidates = (
        df[df["album_image_url"].isna()]
        .drop_duplicates("track_id")
        .sort_values("track_popularity", ascending=False)
        .head(LIMIT)
    )

    total = len(candidates)
    retrieved = 0

    # Retrieve and transform
    for i, (_, row) in enumerate(candidates.iterrows(), 1):
        track_id = row["track_id"]

        print(f"[{i}/{total}] {row['track_name']}")

        try:
            image_url = fetch_artwork(track_id)
        except PermissionError as e:
            print(e)
            break

        if image_url:
            df.loc[
                df["track_id"] == track_id,
                "album_image_url"
            ] = image_url

            retrieved += 1

        time.sleep(DELAY)

    # Load
    df.to_csv(OUTPUT, index=False)

    print("\nPipeline complete")
    print(f"Artwork retrieved: {retrieved}/{total}")
    print(f"Total rows preserved: {len(df)}")
    print(f"Output: {OUTPUT}")


if __name__ == "__main__":
    main()
