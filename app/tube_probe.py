"""Isolated metadata probe; only a small, public projection crosses the API."""
import json
import os
import shutil
import tempfile
import math
import sys
from urllib.parse import urlsplit
from url_guard import validate_url, install_socket_guard, configured_proxy
import yt_dlp

HEIGHTS = (2160, 1440, 1080, 720, 480, 360, 240)


def project(info):
    formats = info.get('formats') or [info]
    video_known = any(f.get('vcodec') is not None or isinstance(f.get('height'), (int, float)) for f in formats)
    audio_known = any(f.get('acodec') is not None for f in formats)
    heights = set()
    for f in formats:
        h = f.get('height')
        if f.get('vcodec') != 'none' and isinstance(h, (int, float)) and math.isfinite(h):
            bucket = next((v for v in HEIGHTS if h >= v - 30), None)
            if bucket:
                heights.add(bucket)
    return {
        'title': str(info.get('title') or info.get('id') or 'Медіа')[:300],
        'uploader': str(info.get('uploader') or info.get('channel') or '')[:150],
        'duration': info.get('duration') if isinstance(info.get('duration'), (int, float)) and math.isfinite(info['duration']) else None,
        'heights': sorted(heights, reverse=True),
        'hasAudio': any(f.get('acodec') not in (None, 'none') for f in formats) if audio_known else None,
        'videoKnown': video_known,
    }


PLAYLIST_PREVIEW = 200


def project_playlist(info):
    entries = []
    for e in (info.get('entries') or [])[:PLAYLIST_PREVIEW]:
        if not isinstance(e, dict):
            continue
        d = e.get('duration')
        entries.append({
            'title': str(e.get('title') or e.get('id') or '—')[:200],
            'duration': d if isinstance(d, (int, float)) and math.isfinite(d) else None,
        })
    count = info.get('playlist_count')
    if not isinstance(count, int) or count < len(entries):
        count = len(entries)
    return {
        'kind': 'playlist',
        'title': str(info.get('title') or info.get('id') or 'Плейлист')[:300],
        'uploader': str(info.get('uploader') or info.get('channel') or '')[:150],
        'duration': None,
        'count': count,
        'entries': entries,
        'heights': [],
        'hasAudio': None,
        'videoKnown': False,
    }


class QuietLogger:
    def debug(self, msg): pass
    def warning(self, msg): pass
    def error(self, msg): pass


def run(url, cookiefile=None):
    try:
        p = urlsplit(url)
        if p.scheme not in ('http', 'https') or not p.hostname or p.username or p.password:
            return {'error': 'Введи публічне HTTP(S) посилання.'}
        if validate_url(url):
            return {'error': 'Ця адреса недоступна для перевірки.'}
        proxy = configured_proxy()
        install_socket_guard(False, proxy_urls=(proxy,), service_urls=('http://127.0.0.1:4416',))
        # noplaylist only matters for URLs naming both a video and a list (watch?v=…&list=…);
        # the UI offers the whole list separately. Flat listing keeps playlists/channels fast.
        opts = {'quiet': True, 'no_warnings': True, 'noplaylist': True,
                'extract_flat': 'in_playlist', 'playlistend': PLAYLIST_PREVIEW,
                'socket_timeout': 10, 'retries': 0, 'extractor_retries': 0,
                'skip_download': True, 'logger': QuietLogger(),
                }
        if proxy:
            opts['proxy'] = proxy
        tmp = None
        if cookiefile and os.path.isfile(cookiefile):
            # yt-dlp rewrites its cookiefile on exit; never touch the uploaded original.
            fd, tmp = tempfile.mkstemp(suffix='.txt')
            os.close(fd)
            shutil.copyfile(cookiefile, tmp)
            opts['cookiefile'] = tmp
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
        finally:
            if tmp:
                os.unlink(tmp)
        if info and info.get('_type') in ('playlist', 'multi_video'):
            return project_playlist(info)
        if not info:
            return {'error': 'Не вдалося визначити доступні формати.'}
        return {'kind': 'single', **project(info)}
    except Exception as exc:
        msg = str(exc).lower()
        if 'sign in' in msg or 'login' in msg or 'not a bot' in msg:
            return {'error': 'Джерело вимагає авторизації. VPS не отримав доступу.'}
        return {'error': 'Не вдалося визначити доступні формати.'}


if __name__ == '__main__':
    print(json.dumps(run(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None), ensure_ascii=False, allow_nan=False))
