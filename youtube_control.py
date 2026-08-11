"""YouTube search & play (finds and opens the first result)."""

import re
import urllib.parse
import urllib.request
import webbrowser


def youtube_search_and_play(query):
    """Returns True if a video was found and opened, False otherwise."""
    encoded_query = urllib.parse.quote(query)
    search_url = f"https://www.youtube.com/results?search_query={encoded_query}"
    req = urllib.request.Request(search_url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        html = urllib.request.urlopen(req, timeout=8).read().decode()
        video_ids = re.findall(r"watch\?v=(\w{11})", html)
        if video_ids:
            target = f"https://www.youtube.com/watch?v={video_ids[0]}"
            webbrowser.open(target)
            return True
    except Exception as e:
        print(f"[YouTube search error]: {e}")
    return False
