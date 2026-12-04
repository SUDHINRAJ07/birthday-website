import io
import unittest
import json
from app import create_app
from models.database import db
from models.user import User
from models.surprise import Surprise, SurpriseAudio
from config import Config

class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    WTF_CSRF_ENABLED = False

class SurpriseLinkTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.client = self.app.test_client()
        self.ctx = self.app.app_context()
        self.ctx.push()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def test_homepage_loads(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Surprise', response.data)

    def test_categories_page(self):
        response = self.client.get('/categories')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Birthday Wishes', response.data)
        self.assertIn(b'Love & Romance', response.data)

    def test_template_gallery(self):
        response = self.client.get('/templates')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Birthday Journey', response.data)

    def test_user_registration_and_login(self):
        # Register
        reg_resp = self.client.post('/auth/register', data={
            'name': 'Test User',
            'email': 'tester@example.com',
            'password': 'password123'
        }, follow_redirects=True)
        self.assertEqual(reg_resp.status_code, 200)

        user = User.query.filter_by(email='tester@example.com').first()
        self.assertIsNotNone(user)
        self.assertTrue(user.check_password('password123'))

        # Logout
        self.client.get('/auth/logout')

        # Login
        login_resp = self.client.post('/auth/login', data={
            'email': 'tester@example.com',
            'password': 'password123'
        }, follow_redirects=True)
        self.assertEqual(login_resp.status_code, 200)

    def test_create_and_view_surprise(self):
        # Create surprise
        resp = self.client.post('/create', data={
            'recipient_name': 'Ananya',
            'sender_name': 'Vikram',
            'headline': 'Happy Birthday Ananya!',
            'message': 'Wishing you all joy and smiles!',
            'category': 'birthday',
            'theme_gradient': 'linear-gradient(135deg, #fff0f5 0%, #fce7f3 50%, #ede9fe 100%)',
            'font_family': 'Playfair Display',
            'text_color': '#1f2937',
            'selected_stickers': json.dumps(['🎂', '✨']),
            'music_track': 'birthday',
            'action_type': 'publish'
        }, follow_redirects=True)
        self.assertEqual(resp.status_code, 200)

        surprise = Surprise.query.filter_by(recipient_name='Ananya').first()
        self.assertIsNotNone(surprise)
        self.assertTrue(len(surprise.slug) >= 8)

        # Public recipient view without login
        public_resp = self.client.get(f'/s/{surprise.slug}')
        self.assertEqual(public_resp.status_code, 200)
        self.assertIn(b'Happy Birthday Ananya!', public_resp.data)
        self.assertIn(b'Ananya', public_resp.data)

    def test_invalid_slug_gives_404(self):
        resp = self.client.get('/s/non_existent_slug_999')
        self.assertEqual(resp.status_code, 404)
        self.assertIn(b'404', resp.data)

    def test_penguin_template_surprise(self):
        # Create surprise using penguin template
        resp = self.client.post('/create', data={
            'recipient_name': 'Priya',
            'sender_name': 'Karthik',
            'headline': 'Happy Birthday Priya!',
            'message': 'Happy Birthday to my favourite person!',
            'template_slug': 'penguin',
            'action_type': 'publish'
        }, follow_redirects=True)
        self.assertEqual(resp.status_code, 200)

        surprise = Surprise.query.filter_by(recipient_name='Priya').first()
        self.assertIsNotNone(surprise)
        self.assertEqual(surprise.template_slug, 'penguin')

        # Test public recipient view
        public_resp = self.client.get(f'/s/{surprise.slug}')
        self.assertEqual(public_resp.status_code, 200)
        self.assertIn(b'PLS ACCEPT THE GIFT', public_resp.data)
        self.assertIn(b'Choose a penguin', public_resp.data)
        self.assertIn(b'MAKE A WISH', public_resp.data)
        self.assertIn(b'Beautiful', public_resp.data)
        self.assertIn(b'Cutie', public_resp.data)

    def test_create_edit_and_stream_custom_uploaded_song(self):
        # Editor displays the custom song upload option
        editor_resp = self.client.get('/create?category=birthday')
        self.assertEqual(editor_resp.status_code, 200)
        self.assertIn(b'custom_audio_upload', editor_resp.data)
        self.assertIn(b'Add Your Own Song', editor_resp.data)

        fake_mp3 = b'ID3\x03\x00\x00\x00\x00\x00\x0fCUSTOM_AUDIO_PAYLOAD_1234567890'
        resp = self.client.post('/create', data={
            'recipient_name': 'Divya',
            'sender_name': 'Arun',
            'headline': 'Happy Birthday Divya!',
            'message': 'Enjoy your custom song surprise!',
            'template_slug': 'classic-birthday',
            'music_track': 'uploaded_song',
            'action_type': 'publish',
            'custom_audio': (io.BytesIO(fake_mp3), 'my_birthday_bgm.mp3')
        }, content_type='multipart/form-data', follow_redirects=True)
        self.assertEqual(resp.status_code, 200)

        surprise = Surprise.query.filter_by(recipient_name='Divya').first()
        self.assertIsNotNone(surprise)
        self.assertEqual(surprise.music_track, 'uploaded_song')
        self.assertIsNotNone(surprise.custom_audio)
        self.assertEqual(surprise.custom_audio.filename, 'my_birthday_bgm.mp3')

        # Classic public view includes custom audio URL
        public_resp = self.client.get(f'/s/{surprise.slug}')
        self.assertEqual(public_resp.status_code, 200)
        expected_audio_path = f'/s/{surprise.slug}/audio'.encode('utf-8')
        self.assertIn(expected_audio_path, public_resp.data)

        # Streaming audio endpoint returns full bytes and supports Range requests
        audio_resp = self.client.get(f'/s/{surprise.slug}/audio')
        self.assertEqual(audio_resp.status_code, 200)
        self.assertEqual(audio_resp.data, fake_mp3)
        self.assertEqual(audio_resp.headers.get('Accept-Ranges'), 'bytes')

        range_resp = self.client.get(
            f'/s/{surprise.slug}/audio',
            headers={'Range': 'bytes=0-9'}
        )
        self.assertEqual(range_resp.status_code, 206)
        self.assertEqual(range_resp.data, fake_mp3[:10])
        self.assertEqual(range_resp.headers.get('Content-Range'), f'bytes 0-9/{len(fake_mp3)}')

        # Penguin view also includes custom audio URL when switched
        surprise.template_slug = 'penguin-scrapbook'
        db.session.commit()
        penguin_resp = self.client.get(f'/s/{surprise.slug}')
        self.assertEqual(penguin_resp.status_code, 200)
        self.assertIn(expected_audio_path, penguin_resp.data)

        # Removing custom audio in edit falls back cleanly
        edit_resp = self.client.post(f'/edit/{surprise.id}', data={
            'recipient_name': 'Divya',
            'sender_name': 'Arun',
            'headline': 'Happy Birthday Divya!',
            'message': 'Updated message!',
            'music_track': 'uploaded_song',
            'remove_custom_audio': '1',
            'action_type': 'publish'
        }, follow_redirects=True)
        self.assertEqual(edit_resp.status_code, 200)
        db.session.expire_all()
        updated = db.session.get(Surprise, surprise.id)
        self.assertIsNone(updated.custom_audio)
        self.assertEqual(updated.music_track, 'custom_song')
        self.assertEqual(SurpriseAudio.query.filter_by(surprise_id=surprise.id).count(), 0)

    def test_invalid_custom_audio_rejected(self):
        resp = self.client.post('/create', data={
            'recipient_name': 'Kavi',
            'headline': 'Happy Birthday Kavi!',
            'message': 'Testing invalid file rejection',
            'music_track': 'uploaded_song',
            'action_type': 'publish',
            'custom_audio': (io.BytesIO(b'not an audio file'), 'notes.txt')
        }, content_type='multipart/form-data', follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIsNone(Surprise.query.filter_by(recipient_name='Kavi').first())

if __name__ == '__main__':
    unittest.main()
