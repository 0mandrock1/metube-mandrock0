import unittest
from app.tube_search import music_item, card_item, youtube_entry, _thumb, _seconds, run
from app.tube_probe import project_playlist


def col(*texts):
    return {'musicResponsiveListItemFlexColumnRenderer': {'text': {'runs': [{'text': t} for t in texts]}}}


THUMBS = {'musicThumbnailRenderer': {'thumbnail': {'thumbnails': [
    {'url': 'https://lh3.googleusercontent.com/a=w60', 'width': 60},
    {'url': 'https://lh3.googleusercontent.com/a=w226', 'width': 226},
    {'url': 'https://lh3.googleusercontent.com/a=w544', 'width': 544},
]}}}


class TubeSearchTests(unittest.TestCase):
    def test_song(self):
        item = music_item({'flexColumns': [col('Robot Rock'), col('Song', ' • ', 'Daft Punk', ' • ', '4:47')],
                           'playlistItemData': {'videoId': 'l4L78W66kCI'}, 'thumbnail': THUMBS})
        self.assertEqual(item['kind'], 'track')
        self.assertEqual(item['url'], 'https://music.youtube.com/watch?v=l4L78W66kCI')
        self.assertEqual(item['author'], 'Daft Punk')
        self.assertEqual(item['duration'], 287)
        self.assertTrue(item['thumbnail'].endswith('w226'))

    def test_album_uses_playlist_id(self):
        item = music_item({'flexColumns': [col('Discovery'), col('Album', ' • ', 'Daft Punk', ' • ', '2001')],
                           'overlay': {'x': {'watchPlaylistEndpoint': {'playlistId': 'OLAK5uy_mz6eafmqdRHSaR4IwG0ll6J6rgv0'}}}})
        self.assertEqual(item['kind'], 'album')
        self.assertEqual(item['year'], '2001')
        self.assertIn('playlist?list=OLAK5uy_', item['url'])

    def test_artists_and_bad_ids_skipped(self):
        self.assertIsNone(music_item({'flexColumns': [col('Daft Punk'), col('Artist', ' • ', '66M')]}))
        self.assertIsNone(music_item({'flexColumns': [col('x'), col('Song', ' • ', 'y')],
                                      'playlistItemData': {'videoId': '../../etc'}}))

    def test_top_card(self):
        item = card_item({'title': {'runs': [{'text': 'Discovery'}]},
                          'subtitle': {'runs': [{'text': 'Album'}, {'text': ' • '}, {'text': 'Daft Punk'}]},
                          'buttons': [{'watchPlaylistEndpoint': {'playlistId': 'OLAK5uy_abcdefghij'}}]})
        self.assertEqual(item['kind'], 'album')

    def test_youtube_entry_rejects_foreign_urls(self):
        self.assertIsNone(youtube_entry({'url': 'http://127.0.0.1/x'}, 'video'))
        ok = youtube_entry({'url': 'https://www.youtube.com/watch?v=a', 'title': 't', 'duration': 61}, 'video')
        self.assertEqual(ok['duration'], 61)

    def test_helpers(self):
        self.assertEqual(_seconds('1:02:03'), 3723)
        self.assertIsNone(_seconds('2013'))
        self.assertEqual(_thumb([{'url': 'http://insecure', 'width': 999}]), '')

    def test_short_query(self):
        self.assertIn('error', run(' a '))

    def test_playlist_projection(self):
        out = project_playlist({'title': 'Album - Discovery', 'playlist_count': 14,
                                'entries': [{'title': 'One More Time', 'duration': 321}, {'id': 'x'}]})
        self.assertEqual(out['kind'], 'playlist')
        self.assertEqual(out['count'], 14)
        self.assertEqual(out['entries'][1]['title'], 'x')
        self.assertFalse(out['videoKnown'])
