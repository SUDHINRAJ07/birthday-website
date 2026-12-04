import base64
from flask import Blueprint, render_template, abort, request, Response
from models.database import db
from models.surprise import Surprise

public_bp = Blueprint('public', __name__)

@public_bp.route('/s/<slug>')
def view_surprise(slug):
    surprise = Surprise.query.filter_by(slug=slug, is_published=True).first()
    if not surprise:
        abort(404)

    # Increment view counter
    try:
        surprise.views = (surprise.views or 0) + 1
        db.session.commit()
    except Exception:
        db.session.rollback()

    if surprise.template_slug in ['penguin', 'penguin-scrapbook']:
        return render_template('surprise_penguin.html', surprise=surprise)

    return render_template('surprise.html', surprise=surprise)


@public_bp.route('/s/<slug>/audio')
def serve_surprise_audio(slug):
    """Streams the creator-uploaded custom song with HTTP Range support for mobile/desktop browsers."""
    surprise = Surprise.query.filter_by(slug=slug).first()
    if not surprise or not surprise.custom_audio:
        abort(404)

    audio_obj = surprise.custom_audio
    data_url = audio_obj.audio_data_url or ''
    b64_payload = data_url.split(',', 1)[1] if ',' in data_url else data_url

    try:
        audio_bytes = base64.b64decode(b64_payload)
    except Exception:
        abort(404)

    total_len = len(audio_bytes)
    mime = audio_obj.mime_type or 'audio/mpeg'
    range_header = request.headers.get('Range')

    if range_header and range_header.startswith('bytes='):
        byte_range = range_header.replace('bytes=', '', 1).split(',')[0].strip()
        parts = byte_range.split('-')
        if len(parts) == 2:
            start_str, end_str = parts
            if start_str == '' and end_str.isdigit():
                suffix_len = int(end_str)
                start = max(0, total_len - suffix_len)
                end = total_len - 1
            elif start_str.isdigit():
                start = int(start_str)
                end = int(end_str) if end_str.isdigit() else total_len - 1
            else:
                start, end = 0, total_len - 1

            if start >= total_len or start > end:
                return Response(
                    status=416,
                    headers={'Content-Range': f'bytes */{total_len}'}
                )

            end = min(end, total_len - 1)
            chunk = audio_bytes[start:end + 1]
            return Response(
                chunk,
                status=206,
                mimetype=mime,
                headers={
                    'Content-Range': f'bytes {start}-{end}/{total_len}',
                    'Accept-Ranges': 'bytes',
                    'Content-Length': str(len(chunk)),
                    'Cache-Control': 'public, max-age=3600',
                },
                direct_passthrough=True,
            )

    return Response(
        audio_bytes,
        status=200,
        mimetype=mime,
        headers={
            'Accept-Ranges': 'bytes',
            'Content-Length': str(total_len),
            'Cache-Control': 'public, max-age=3600',
        },
        direct_passthrough=True,
    )
