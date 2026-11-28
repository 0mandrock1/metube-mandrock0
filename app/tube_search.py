"""Isolated free-text search over YouTube and YouTube Music.

Runs as a subprocess (like tube_probe) so a slow or hostile extractor response
never blocks the server loop. Only a small public projection crosses the API.
"""
import json
import math
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote_plus

from url_guard import install_socket_guard, configured_proxy
import yt_dlp

MAX_QUERY = 200
YT_VIDEOS = 12
YT_PLAYLISTS = 6
# YouTube search filter "type: playlist"
YT_PLAYLIST_FILTER = 'EgIQAw%3D%3D'
MUSIC_KINDS = {
    'song': 'track', 'video': 'video', 'episode': 'video',
    'album': 'album', 'single': 'album', 'ep': 'album',
    'playlist': 'playlist',
}
_DURATION = re.compile(r'^(\d+:)?\d{1,2}:\d{2}$')
_DATE = re.compile(r'^[A-Z][a-z]{2} \d{1,2}(, \d{4})?$')


# Search goes direct: through WARP, YouTube Music answers with a thinner, other-region
# result set. The proxy is only the fallback when the direct request fails.
_VIA_PROXY = False


class QuietLogger:
    def debug(self, msg): pass
    def warning(self, msg): pass
    def error(self, msg): pass


def _ydl(extra=None):
    opts = {'quiet': True, 'no_warnings': True, 'skip_download': True,
            'socket_timeout': 10, 'retries': 0, 'extractor_retries': 0,
            'logger': QuietLogger()}
    if _VIA_PROXY and configured_proxy():
        opts['proxy'] = configured_proxy()
    opts.update(extra or {})
    return yt_dlp.YoutubeDL(opts)


def _num(v):
    return v if isinstance(v, (int, float)) and math.isfinite(v) else None


def _text(v, limit=300):
    return str(v)[:limit] if v else ''


def _thumb(thumbs, prefer_width=480):
    best = None
    for t in thumbs or []:
        url = t.get('url') if isinstance(t, dict) else None
        if not isinstance(url, str) or not url.startswith('https://'):
            continue
        w = _num(t.get('width')) or 0
        if best is None or (best[0] < prefer_width and w > best[0]) or (w >= prefer_width and w < best[0]):
            best = (w, url)
    return best[1] if best else ''


def _seconds(text):
    if not _DURATION.match(text or ''):
        return None
    total = 0
    for part in text.split(':'):
        total = total * 60 + int(part)
    return total


def youtube_entry(e, kind):
    url = e.get('url') or ''
    if not isinstance(url, str) or not url.startswith('https://www.youtube.com/'):
        return None
    return {
        'source': 'youtube', 'kind': kind,
        'id': _text(e.get('id'), 64),
        'url': url,
        'title': _text(e.get('title')) or 'Без назви',
        'author': _text(e.get('channel') or e.get('uploader'), 150),
        'duration': _num(e.get('duration')),
        'count': _num(e.get('playlist_count')),
        'thumbnail': _thumb(e.get('thumbnails')),
    }


def search_youtube(query):
    q = quote_plus(query)
    out = []
    with _ydl({'extract_flat': 'in_playlist', 'playlistend': YT_VIDEOS}) as ydl:
        info = ydl.extract_info(f'ytsearch{YT_VIDEOS}:{query}', download=False)
        for e in (info or {}).get('entries') or []:
            item = youtube_entry(e, 'video')
            if item:
                out.append(item)
    with _ydl({'extract_flat': 'in_playlist', 'playlistend': YT_PLAYLISTS}) as ydl:
        info = ydl.extract_info(
            f'https://www.youtube.com/results?search_query={q}&sp={YT_PLAYLIST_FILTER}', download=False)
        for e in (info or {}).get('entries') or []:
            if '/playlist?list=' in str(e.get('url') or ''):
                item = youtube_entry(e, 'playlist')
                if item:
                    out.append(item)
    return out


def _runs(col):
    renderer = (col or {}).get('musicResponsiveListItemFlexColumnRenderer') or {}
    return [r.get('text', '') for r in ((renderer.get('text') or {}).get('runs') or [])]


def _find_key(obj, key):
    """First value for *key* anywhere in a nested dict/list (depth-first)."""
    stack = [obj]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            if key in cur and isinstance(cur[key], str):
                return cur[key]
            stack.extend(reversed(list(cur.values())))
        elif isinstance(cur, list):
            stack.extend(reversed(cur))
    return None


def music_item(m):
    cols = m.get('flexColumns') or []
    title = ''.join(_runs(cols[0])) if cols else ''
    meta = [t for t in (_runs(cols[1]) if len(cols) > 1 else []) if t.strip() and t.strip() != '•']
    if not title or not meta:
        return None
    kind = MUSIC_KINDS.get(meta[0].strip().lower())
    if not kind:
        return None  # artists, profiles, podcasts: not a single downloadable thing
    rest = meta[1:]
    duration = None
    for t in rest:
        duration = duration or _seconds(t.strip())
    count = None
    for t in rest:
        mt = re.match(r'^([\d,]+) (songs|tracks|пісень|треків)', t.strip())
        if mt:
            count = int(mt.group(1).replace(',', ''))
    author = next((t for t in rest if not _seconds(t.strip()) and not re.match(r'^\d{4}$', t.strip())
                   and not _DATE.match(t.strip()) and 'views' not in t and 'songs' not in t), '')
    year = next((t for t in rest if re.match(r'^\d{4}$', t.strip())), '')
    thumbs = (((m.get('thumbnail') or {}).get('musicThumbnailRenderer') or {}).get('thumbnail') or {}).get('thumbnails')
    if kind in ('track', 'video'):
        vid = (m.get('playlistItemData') or {}).get('videoId') or _find_key(m.get('overlay'), 'videoId')
        if not vid or not re.match(r'^[\w-]{6,20}$', vid):
            return None
        url, ident = f'https://music.youtube.com/watch?v={vid}', vid
    else:
        pid = _find_key(m.get('overlay'), 'playlistId') or _find_key(m.get('menu'), 'playlistId')
        if not pid or not re.match(r'^[\w-]{6,80}$', pid):
            return None
        url, ident = f'https://music.youtube.com/playlist?list={pid}', pid
    return {
        'source': 'music', 'kind': kind, 'id': ident, 'url': url,
        'title': _text(title), 'author': _text(author.strip(), 150),
        'year': year.strip(), 'duration': duration, 'count': count,
        'thumbnail': _thumb(thumbs, 226),
    }


def card_item(c):
    """The 'top result' card uses another renderer; map it onto the list-item shape."""
    def col(runs):
        return {'musicResponsiveListItemFlexColumnRenderer': {'text': {'runs': runs or []}}}
    return music_item({
        'flexColumns': [col((c.get('title') or {}).get('runs')), col((c.get('subtitle') or {}).get('runs'))],
        'thumbnail': c.get('thumbnail'),
        'overlay': {'buttons': c.get('buttons'), 'overlay': c.get('thumbnailOverlay'), 'tap': c.get('onTap')},
    })


def search_music(query):
    with _ydl() as ydl:
        ie = ydl.get_info_extractor('YoutubeMusicSearchURL')
        data = ie._call_api('search', {'query': query}, None, default_client='web_music')
    tabs = (((data or {}).get('contents') or {}).get('tabbedSearchResultsRenderer') or {}).get('tabs') or []
    out, seen = [], set()
    for tab in tabs[:1]:
        sections = ((((tab.get('tabRenderer') or {}).get('content') or {})
                     .get('sectionListRenderer') or {}).get('contents') or [])
        for sec in sections:
            card = sec.get('musicCardShelfRenderer')
            item = card_item(card) if card else None
            if item and item['url'] not in seen:
                seen.add(item['url'])
                out.append(item)
            box = sec.get('itemSectionRenderer') or sec.get('musicShelfRenderer') or {}
            for it in box.get('contents') or []:
                m = it.get('musicResponsiveListItemRenderer')
                item = music_item(m) if m else None
                if item and item['url'] not in seen:
                    seen.add(item['url'])
                    out.append(item)
    return out[:24]


def _safe(fn, query):
    try:
        return fn(query), None
    except Exception as exc:  # noqa: BLE001 — never leak extractor internals
        msg = str(exc).lower()
        if 'sign in' in msg or 'not a bot' in msg:
            return [], 'Джерело вимагає авторизації.'
        return [], 'Джерело не відповіло.'


def _search_both(query):
    with ThreadPoolExecutor(max_workers=2) as pool:
        yt = pool.submit(_safe, search_youtube, query)
        mu = pool.submit(_safe, search_music, query)
        return yt.result(), mu.result()


def run(query):
    global _VIA_PROXY
    query = ' '.join(str(query or '').split())[:MAX_QUERY]
    if len(query) < 2:
        return {'error': 'Запит закороткий.'}
    install_socket_guard(False, proxy_urls=(configured_proxy(),), service_urls=('http://127.0.0.1:4416',))
    (yt_items, yt_err), (mu_items, mu_err) = _search_both(query)
    if (yt_err or mu_err) and configured_proxy():
        _VIA_PROXY = True
        (yt2, yt2_err), (mu2, mu2_err) = _search_both(query)
        if yt_err and not yt2_err:
            yt_items, yt_err = yt2, None
        if mu_err and not mu2_err:
            mu_items, mu_err = mu2, None
    if yt_err and mu_err:
        return {'error': yt_err}
    return {'query': query, 'youtube': yt_items, 'music': mu_items,
            'errors': {k: v for k, v in (('youtube', yt_err), ('music', mu_err)) if v}}


if __name__ == '__main__':
    print(json.dumps(run(sys.argv[1] if len(sys.argv) > 1 else ''), ensure_ascii=False, allow_nan=False))
