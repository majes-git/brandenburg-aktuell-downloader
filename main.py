#!/usr/bin/env python3
"""
Downloader for the daily 'Brandenburg aktuell' video from RBB.
Fetches the stream URL, downloads the MP4 file, and sends a Pushover
notification on success.
"""

import argparse
import os
import re
import requests
from urllib.parse import urljoin
from datetime import date, datetime

# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #

# Target output path for the downloaded video.
PATH = "/data/video/brandenburg-aktuell.mp4"

# Expected title string appearing on the entry page for today's broadcast.
MAGIC_STRING = f"Brandenburg aktuell vom {date.today():%d.%m.%Y}"


# --------------------------------------------------------------------------- #
# Helper Functions
# --------------------------------------------------------------------------- #


def load_tokens(config_filename: str = ".brandenburg-aktuell-downloader.tokens"):
    """
    Load Pushover APP_TOKEN and USER_KEY from a configuration file located in
    the user's home directory. If the file does not exist, the user is prompted
    to enter both values, which are then written to the file.

    Parameters
    ----------
    config_filename : str, optional
        File name (not full path) of the token file within the user's home
        directory.

    Returns
    -------
    (str, str)
        A tuple containing (APP_TOKEN, USER_KEY).
    """
    home = os.path.expanduser("~")
    config_path = os.path.join(home, config_filename)

    app_token = None
    user_key = None

    if os.path.isfile(config_path):
        # Read tokens from existing config file
        with open(config_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("APP_TOKEN="):
                    app_token = line.split("=", 1)[1].strip()
                elif line.startswith("USER_KEY="):
                    user_key = line.split("=", 1)[1].strip()
    else:
        # Prompt for missing tokens, then store for future use
        app_token = input("Enter APP_TOKEN: ").strip()
        user_key = input("Enter USER_KEY: ").strip()

        with open(config_path, "w", encoding="utf-8") as f:
            f.write(f"APP_TOKEN={app_token}\n")
            f.write(f"USER_KEY={user_key}\n")

    return app_token, user_key


def file_changed_today(filepath: str) -> bool:
    """
    Check whether the given file exists and was last modified today.

    Parameters
    ----------
    filepath : str
        Path to the file to test.

    Returns
    -------
    bool
        True if the file exists and was modified today; False otherwise.
    """
    if not os.path.isfile(filepath):
        return False

    mtime = os.path.getmtime(filepath)
    modified_date = datetime.fromtimestamp(mtime).date()
    return modified_date == datetime.today().date()


def get_content(base_url: str, location: str) -> str | None:
    """
    Fetch an HTTP resource via GET and return its text content.

    Parameters
    ----------
    base_url : str
        The URL base (e.g. domain).
    location : str
        Relative URL path to join with the base.

    Returns
    -------
    str or None
        Page content if the request succeeds (HTTP 200), None otherwise.
    """
    full_url = urljoin(base_url, location)
    response = requests.get(full_url)
    if response.status_code == 200:
        return response.text
    return None


def get_brandenburg_aktuell_url() -> str | None:
    """
    Fetch the Brandenburg aktuell entry page, verify that it contains today's
    expected title (MAGIC_STRING), and extract the MP4 download URL.

    Returns
    -------
    str or None
        Direct URL to the MP4 video if found, otherwise None.
    """
    url = "https://www.rbb-online.de/"
    entry_location = "brandenburgaktuell/"
    prefix = "https://rbbmediapmdp-a.akamaihd.net/content/"
    suffix = "_hd1080-avc1080.mp4"

    entry_content = get_content(url, entry_location)
    if not entry_content or MAGIC_STRING not in entry_content:
        return None

    # Find daily archive subpage
    match = re.search(
        r'href="(/brandenburgaktuell/archiv/\d{8}_\d{4}\.html)"',
        entry_content,
    )
    if not match:
        return None

    sub_location = match.group(1)
    sub_content = get_content(url, sub_location)
    if not sub_content:
        return None

    # Extract content ID from M3U8 URL
    match = re.search(
        r'"contentUrl"\s*:\s*".*/content/(.*)_.*\.m3u8"',
        sub_content,
    )
    if not match:
        return None

    return prefix + match.group(1) + suffix


def download_video(url: str, output_path: str, chunk_size: int = 8192):
    """
    Stream and download a video file from a URL to local storage.

    Parameters
    ----------
    url : str
        Direct URL to the video resource.
    output_path : str
        Local file path for the downloaded video.
    chunk_size : int, optional
        Size of streamed chunks in bytes (default 8192).
    """
    with requests.get(url, stream=True) as response:
        response.raise_for_status()

        with open(output_path, "wb") as f:
            for chunk in response.iter_content(chunk_size=chunk_size):
                if chunk:  # Filter keep-alive chunks
                    f.write(chunk)


def send_notification(message: str, app_token: str, user_key: str):
    """
    Send a Pushover notification.

    Parameters
    ----------
    message : str
        Notification text.
    app_token : str
        Pushover application token.
    user_key : str
        Recipient user key.
    """
    requests.post(
        "https://api.pushover.net/1/messages.json",
        data={
            "message": message,
            "token": app_token,
            "user": user_key,
        },
    )


# --------------------------------------------------------------------------- #
# Main Entry Point
# --------------------------------------------------------------------------- #


def main():
    """Main workflow: argument parsing, condition checks, fetch URL, download video."""

    # Argument parsing -------------------------------------------------------
    parser = argparse.ArgumentParser(
        description="Download today's 'Brandenburg aktuell' video."
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force download even if output file was already updated today.",
    )
    args = parser.parse_args()

    # Load tokens ------------------------------------------------------------
    app_token, user_key = load_tokens()

    # Skip if already downloaded today unless --force is used ----------------
    if file_changed_today(PATH) and not args.force:
        # Nothing to do.
        return

    stream_url = get_brandenburg_aktuell_url()
    if stream_url:
        download_video(stream_url, PATH)
        send_notification("Video was downloaded.", app_token, user_key)


if __name__ == "__main__":
    main()
