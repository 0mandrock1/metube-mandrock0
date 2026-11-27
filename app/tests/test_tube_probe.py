import unittest
from app.tube_probe import project, run
from app.dl_formats import get_format, get_opts


class TubeProbeTests(unittest.TestCase):
    def test_real_formats(self):
        result = project({'title': 'test', 'formats': [
            {'vcodec': 'avc1', 'acodec': 'none', 'height': 720},
            {'vcodec': 'none', 'acodec': 'aac'},
        ]})
        self.assertEqual(result['heights'], [720])
        self.assertTrue(result['hasAudio'])
        self.assertTrue(result['videoKnown'])

    def test_unknown_is_not_absent(self):
        result = project({'title': 'direct file'})
        self.assertIsNone(result['hasAudio'])
        self.assertFalse(result['videoKnown'])

    def test_loopback_rejected(self):
        self.assertIn('error', run('http://127.0.0.1:18083/'))

    def test_raw_no_conversion(self):
        self.assertEqual(get_format('audio','auto','raw','best'), 'bestaudio')
        self.assertFalse(get_opts('audio','auto','raw','best',{})['postprocessors'])

    def test_aac_profile_selects_best_source(self):
        self.assertEqual(get_format('audio','auto','m4a','256'), 'bestaudio')
        self.assertEqual(get_opts('audio','auto','m4a','256',{})['postprocessors'][0]['preferredquality'], '256')
