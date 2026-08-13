import base64  # add to your existing imports at the top
import difflib
import re
from typing import Optional


def parse_iso8601_duration(duration_str: str) -> int:
    """Parses an ISO 8601 duration string (e.g., 'PT3M20S', 'PT1H2M3S') into total seconds."""
    import re
    if not duration_str:
        return 0
    match = re.match(r'PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?', duration_str)
    if not match:
        return 0
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2) or 0)
    seconds = int(match.group(3) or 0)
    return hours * 3600 + minutes * 60 + seconds


def parse_duration_to_seconds(duration_str: Optional[str]) -> Optional[int]:
    if not duration_str:
        return None
    try:
        parts = duration_str.split(':')
        if len(parts) == 2:
            return int(parts[0]) * 60 + int(parts[1])
        elif len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
        elif parts[0].isdigit():
            return int(parts[0])
    except Exception:
        pass
    return None


def calculate_match_score(q_title: str, q_artist: str, r_title: str, r_artist: str, q_duration_sec: Optional[int], r_duration_sec: Optional[int]) -> int:
    # Normalize titles for matching: strip hyphens/special characters
    q_title_norm = re.sub(r'[-–—_.]', ' ', q_title.lower().strip())
    q_title_norm = " ".join(q_title_norm.split())
    r_title_norm = re.sub(r'[-–—_.]', ' ', r_title.lower().strip())
    r_title_norm = " ".join(r_title_norm.split())
    
    # Calculate basic similarity ratio
    ratio_sim = difflib.SequenceMatcher(None, q_title_norm, r_title_norm).ratio()
    
    # Check for substring matches to handle spelling variants (e.g. "Jashn E Bahaaraa" containing/contained by "Jashn E Bahaara")
    # or minor character suffixes
    is_substring = (q_title_norm in r_title_norm) or (r_title_norm in q_title_norm)
    
    # If it is a substring match and the short string is long enough (e.g., > 5 chars), reward it with a high base score
    if is_substring and min(len(q_title_norm), len(r_title_norm)) > 5:
        t_sim = max(ratio_sim, 0.95)
    else:
        t_sim = ratio_sim
    
    q_artist_clean = q_artist.lower().strip()
    r_artist_clean = r_artist.lower().strip()
    a_sim = difflib.SequenceMatcher(None, q_artist_clean, r_artist_clean).ratio()
    
    # Check if either artist string contains part of the other's principal tokens
    # e.g., "Monali Thakur" vs "Monali Thakur, Ranveer Singh" or "Ranveer Singh, Sonakshi Sinha" vs "Amit Trivedi, Monali Thakur"
    # Often YouTube lists actors: "Ranveer Singh, Sonakshi Sinha" but Spotify lists singers: "Monali Thakur, Amit Trivedi"
    # In these cases, we want to allow matching if we have a very clean title match, but not let artist mismatch tank the score.
    # Let's check if the query artists are primarily actors or if we can find any overlap
    q_tokens = set(re.findall(r'\w+', q_artist_clean))
    r_tokens = set(re.findall(r'\w+', r_artist_clean))
    has_overlap = len(q_tokens.intersection(r_tokens)) > 0
    
    primary_q_artist = q_artist_clean.split(',')[0].strip()
    has_primary = primary_q_artist in r_artist_clean or r_artist_clean in primary_q_artist
    
    artist_score = max(0.95 if (has_primary or has_overlap) else 0.0, a_sim)
    
    duration_score = 1.0
    if q_duration_sec is not None and r_duration_sec is not None:
        diff = abs(q_duration_sec - r_duration_sec)
        if diff <= 5:
            duration_score = 1.0
        elif diff <= 15:
            duration_score = 0.8
        elif diff <= 30:
            duration_score = 0.5
        elif diff <= 60:
            duration_score = 0.2
        else:
            duration_score = 0.0
            
    # If the title matches nearly perfectly, we should allow matching even if the artist metadata differs
    # (e.g. YouTube shows actors 'Ranveer Singh, Sonakshi Sinha' but Spotify shows singer 'Monali Thakur')
    if t_sim >= 0.82:
        artist_score = max(artist_score, 0.90)

    score = int((t_sim * 0.5 + artist_score * 0.3 + duration_score * 0.2) * 100)
    return min(100, max(0, score))


def parse_youtube_title(raw_title: str):
    """
    Parses a YouTube video title into (title, artist) tuple.
    Handles common patterns like:
      - "Song Name - Artist Name (Official Audio)"
      - "Artist Name - Song Name | Official Video"
      - "Song Name feat. Artist (Lyric Video)"
      - "Artist - Topic" channel style (passed through as-is)
    Returns (cleaned_title, artist_or_empty_string).
    """
    # Strip common suffix noise first
    noise_suffixes = [
        r'\s*\(Official (Audio|Video|Music Video|MV|Lyric Video|Lyrics|HD|4K|Visualizer)\)',
        r'\s*\[Official (Audio|Video|Music Video|Lyrics|HD|4K)\]',
        r'\s*\(Lyric(s)? Video\)',
        r'\s*\[Lyric(s)? Video\]',
        r'\s*\(Full (Song|Audio|Video)\)',
        r'\s*\[Full (Song|Audio|Video)\]',
        r'\s*\(Audio\)',
        r'\s*\[Audio\]',
        r'\s*\(HD\)',
        r'\s*\[HD\]',
        r'\s*\| Official.*$',
    ]
    cleaned = raw_title.strip()
    for pattern in noise_suffixes:
        cleaned = re.sub(pattern, '', cleaned, flags=re.IGNORECASE).strip()

    # Protect "E-" prefix variations (like Jashn-E-Bahaaraa) by replacing them with a placeholder
    def protect_match(m):
        full = m.group(0)
        e_char = 'E' if 'E' in full else 'e'
        return f"__HYPHEN_{e_char}_HYPHEN__"

    # Match " - E-", "-E-", " - E - ", etc.
    protect_regex = r'\s*[-–—]\s*[Ee]\s*[-–—]\s*|\s*[-–—]\s*[Ee]-([^\s])'
    protected = re.sub(protect_regex, protect_match, cleaned)

    def restore(val: str) -> str:
        val = val.replace("__HYPHEN_E_HYPHEN__", "-E-")
        val = val.replace("__HYPHEN_e_HYPHEN__", "-e-")
        return val

    # Pattern 1: "Title - Artist" (most common YouTube format)
    dash_match = re.match(r'^(.+?)\s*[-–—]\s*(.+)$', protected)
    if dash_match:
        part_a = dash_match.group(1).strip()
        part_b = dash_match.group(2).strip()
        
        # Heuristic: if part_b is shorter (likely artist name), use Title - Artist order
        # But if part_b contains the protected title placeholder, it's not the artist.
        is_artist_b = (len(part_b.split()) <= 3 or re.search(r'\b(feat\.|ft\.|&)\b', part_b, re.IGNORECASE)) and "__HYPHEN_" not in part_b
        
        if is_artist_b:
            return restore(part_a), restore(part_b)
        else:
            return restore(part_b), restore(part_a)

    # Pattern 2: "Title | Artist" pipe-separated
    pipe_match = re.match(r'^(.+?)\s*\|\s*(.+)$', protected)
    if pipe_match:
        return restore(pipe_match.group(1).strip()), restore(pipe_match.group(2).strip())

    # Fallback: return the whole title as-is, no artist
    return restore(protected), ""


