"""Isolated metadata probe; only a small, public projection crosses the API."""
import json
import math
import sys
from urllib.parse import urlsplit
from url_guard import validate_url, install_socket_guard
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


class QuietLogger:
    def debug(self, msg): pass
    def warning(self, msg): pass
    def error(self, msg): pass


def run(url):
    try:
        p = urlsplit(url)
        if p.scheme not in ('http', 'https') or not p.hostname or p.username or p.password:
            return {'error': 'Введи публічне HTTP(S) посилання.'}
        if validate_url(url):
            return {'error': 'Ця адреса недоступна для перевірки.'}
        install_socket_guard(False, service_urls=('http://127.0.0.1:4416',))
        opts = {'quiet': True, 'no_warnings': True, 'noplaylist': True,
                'socket_timeout': 10, 'retries': 0, 'extractor_retries': 0,
                'skip_download': True, 'logger': QuietLogger(),
                }
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
        if not info or info.get('_type') in ('playlist', 'multi_video'):
            return {'error': 'Для плейлиста використай звичайне завантаження.'}
        return project(info)
    except Exception as exc:
        msg = str(exc).lower()
        if 'sign in' in msg or 'login' in msg or 'not a bot' in msg:
            return {'error': 'Джерело вимагає авторизації. VPS не отримав доступу.'}
        return {'error': 'Не вдалося визначити доступні формати.'}


if __name__ == '__main__':
    print(json.dumps(run(sys.argv[1]), ensure_ascii=False, allow_nan=False))
