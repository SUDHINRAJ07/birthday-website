import os
import secrets
import base64
from flask import Blueprint, render_template, request, redirect, url_for, flash, session, current_app
from werkzeug.utils import secure_filename
from models.database import db
from models.surprise import Surprise, SurpriseImage, SurpriseAudio
from models.settings import SurpriseSettings

surprise_bp = Blueprint('surprise', __name__)

AUDIO_MIME_MAP = {
    'mp3': 'audio/mpeg',
    'mpeg': 'audio/mpeg',
    'wav': 'audio/wav',
    'ogg': 'audio/ogg',
    'm4a': 'audio/mp4',
    'mp4': 'audio/mp4',
    'aac': 'audio/aac',
    'webm': 'audio/webm',
}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in current_app.config['ALLOWED_EXTENSIONS']

def allowed_audio_file(filename):
    allowed = current_app.config.get('ALLOWED_AUDIO_EXTENSIONS', set(AUDIO_MIME_MAP.keys()))
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in allowed

def generate_unique_slug():
    while True:
        # Generates an 8-character hex slug like '7f8a92bc'
        slug = secrets.token_hex(4)
        if not Surprise.query.filter_by(slug=slug).first():
            return slug

def process_surprise_photos(surprise_id, req):
    """Saves individual slot uploads (photo_slot_1..7) and multi-upload photos in order as permanent Base64 Data URIs"""
    upload_folder = current_app.config['UPLOAD_FOLDER']
    os.makedirs(upload_folder, exist_ok=True)

    slot_images = {}
    for slot_num in range(1, 8):
        sfile = req.files.get(f'photo_slot_{slot_num}')
        if sfile and allowed_file(sfile.filename):
            fname = secure_filename(sfile.filename)
            unique_name = f"{secrets.token_hex(6)}_{fname}"
            filepath = os.path.join(upload_folder, unique_name)
            file_bytes = sfile.read()
            # Save local copy
            try:
                with open(filepath, 'wb') as f:
                    f.write(file_bytes)
            except Exception:
                pass
            
            # Convert to permanent Data URI so images never vanish upon ephemeral container restart
            ext = fname.rsplit('.', 1)[1].lower() if '.' in fname else 'jpeg'
            mime = 'image/png' if ext == 'png' else 'image/webp' if ext == 'webp' else 'image/gif' if ext == 'gif' else 'image/jpeg'
            b64_data = base64.b64encode(file_bytes).decode('utf-8')
            img_url = f"data:{mime};base64,{b64_data}"
            slot_images[slot_num] = img_url

    multi_files = req.files.getlist('photos')
    multi_urls = []
    for file in multi_files:
        if file and allowed_file(file.filename):
            fname = secure_filename(file.filename)
            unique_name = f"{secrets.token_hex(6)}_{fname}"
            filepath = os.path.join(upload_folder, unique_name)
            file_bytes = file.read()
            try:
                with open(filepath, 'wb') as f:
                    f.write(file_bytes)
            except Exception:
                pass
            
            ext = fname.rsplit('.', 1)[1].lower() if '.' in fname else 'jpeg'
            mime = 'image/png' if ext == 'png' else 'image/webp' if ext == 'webp' else 'image/gif' if ext == 'gif' else 'image/jpeg'
            b64_data = base64.b64encode(file_bytes).decode('utf-8')
            img_url = f"data:{mime};base64,{b64_data}"
            multi_urls.append(img_url)

    all_ordered_urls = []
    for slot_num in range(1, 8):
        if slot_num in slot_images:
            all_ordered_urls.append(slot_images[slot_num])
        elif multi_urls:
            all_ordered_urls.append(multi_urls.pop(0))
    all_ordered_urls.extend(multi_urls)

    for img_url in all_ordered_urls:
        img = SurpriseImage(surprise_id=surprise_id, image_url=img_url)
        db.session.add(img)

def process_surprise_audio(surprise, req):
    """Stores or updates creator-uploaded custom audio file in SurpriseAudio as a permanent Data URI."""
    if req.form.get('remove_custom_audio') == '1' and surprise.custom_audio:
        db.session.delete(surprise.custom_audio)
        surprise.custom_audio = None
        db.session.flush()

    audio_file = req.files.get('custom_audio')
    if not audio_file or not audio_file.filename:
        return 'none'

    if not allowed_audio_file(audio_file.filename):
        return 'invalid_type'

    file_bytes = audio_file.read()
    if not file_bytes:
        return 'empty'

    max_audio_bytes = current_app.config.get('MAX_AUDIO_BYTES', 12 * 1024 * 1024)
    if len(file_bytes) > max_audio_bytes:
        return 'too_large'

    fname = secure_filename(audio_file.filename) or 'custom_song.mp3'
    ext = fname.rsplit('.', 1)[1].lower() if '.' in fname else 'mp3'
    mime = AUDIO_MIME_MAP.get(ext, 'audio/mpeg')
    b64_data = base64.b64encode(file_bytes).decode('utf-8')
    data_url = f"data:{mime};base64,{b64_data}"

    if surprise.custom_audio:
        surprise.custom_audio.filename = fname
        surprise.custom_audio.mime_type = mime
        surprise.custom_audio.audio_data_url = data_url
    else:
        audio_record = SurpriseAudio(
            surprise_id=surprise.id,
            filename=fname,
            mime_type=mime,
            audio_data_url=data_url
        )
        db.session.add(audio_record)

    return 'saved'

@surprise_bp.route('/create', methods=['GET', 'POST'])
def create_surprise():
    category = request.args.get('category', 'birthday')
    template = request.args.get('template', 'classic-birthday')

    if request.method == 'POST':
        recipient_name = request.form.get('recipient_name', '').strip()
        sender_name = request.form.get('sender_name', '').strip()
        headline = request.form.get('headline', '').strip()
        message = request.form.get('message', '').strip()
        category = request.form.get('category', 'birthday')
        template = request.form.get('template_slug') or request.form.get('template') or request.args.get('template', 'classic-birthday')
        theme_gradient = request.form.get('theme_gradient')
        font_family = request.form.get('font_family')
        text_color = request.form.get('text_color', '#1f2937')
        stickers_json = request.form.get('selected_stickers')
        music_track = request.form.get('music_track', 'lofi')
        passcode = request.form.get('passcode', '8285').strip() or '8285'
        special_date = request.form.get('special_date', 'Nov 4')
        cake_choice = request.form.get('cake_choice', 'princess')
        character_choice = request.form.get('character_choice', 'teddy')
        bond_traits_json = request.form.get('bond_traits', '["Sweet", "Loyal", "My rock"]')
        action_type = request.form.get('action_type', 'publish')

        if not recipient_name or not headline or not message:
            flash('Please fill in all required fields (Recipient Name, Headline, and Message).', 'error')
            return render_template('editor.html', category=category)

        slug = generate_unique_slug()
        is_published = (action_type == 'publish')
        user_id = session.get('user_id')

        surprise = Surprise(
            user_id=user_id,
            category=category,
            template_slug=template,
            recipient_name=recipient_name,
            sender_name=sender_name,
            special_date=special_date,
            headline=headline,
            message=message,
            cake_choice=cake_choice,
            character_choice=character_choice,
            bond_traits_json=bond_traits_json,
            theme_gradient=theme_gradient,
            font_family=font_family,
            text_color=text_color,
            stickers_json=stickers_json,
            music_track=music_track,
            passcode=passcode,
            slug=slug,
            is_published=is_published
        )

        db.session.add(surprise)
        db.session.flush()

        # Handle uploaded photos (slots and multi)
        process_surprise_photos(surprise.id, request)

        # Handle creator-uploaded custom audio
        audio_status = process_surprise_audio(surprise, request)
        if audio_status == 'invalid_type':
            db.session.rollback()
            flash('Unsupported audio format! Please upload MP3, M4A, WAV, OGG, or AAC.', 'error')
            return render_template('editor.html', category=category, template=template, surprise=None)
        if audio_status == 'too_large':
            db.session.rollback()
            flash('Song file is too large! Please upload an audio file under 12 MB.', 'error')
            return render_template('editor.html', category=category, template=template, surprise=None)
        if surprise.music_track == 'uploaded_song' and audio_status != 'saved':
            surprise.music_track = 'custom_song'
            flash('No custom song file was attached, so the default Birthday BGM was selected.', 'info')

        # Create default settings
        settings = SurpriseSettings(surprise_id=surprise.id)
        db.session.add(settings)

        db.session.commit()

        if is_published:
            flash('Your magical surprise has been published! 🎉', 'success')
            return redirect(url_for('surprise.success_page', slug=slug))
        else:
            flash('Draft saved successfully! 📝', 'success')
            return redirect(url_for('surprise.my_creations'))

    return render_template('editor.html', category=category, template=template, surprise=None)

@surprise_bp.route('/edit/<int:id>', methods=['GET', 'POST'])
def edit_surprise(id):
    surprise = Surprise.query.get_or_404(id)

    # Authorization check if user logged in
    user_id = session.get('user_id')
    if surprise.user_id and surprise.user_id != user_id:
        flash('You are not authorized to edit this surprise.', 'error')
        return redirect(url_for('main.index'))

    if request.method == 'POST':
        surprise.recipient_name = request.form.get('recipient_name', '').strip()
        surprise.sender_name = request.form.get('sender_name', '').strip()
        surprise.headline = request.form.get('headline', '').strip()
        surprise.message = request.form.get('message', '').strip()
        surprise.theme_gradient = request.form.get('theme_gradient')
        surprise.font_family = request.form.get('font_family')
        surprise.text_color = request.form.get('text_color', '#1f2937')
        surprise.stickers_json = request.form.get('selected_stickers')
        surprise.music_track = request.form.get('music_track', 'lofi')
        if request.form.get('passcode'):
            surprise.passcode = request.form.get('passcode').strip()

        action_type = request.form.get('action_type', 'publish')
        surprise.is_published = (action_type == 'publish')

        # Handle photos (slots and multi)
        process_surprise_photos(surprise.id, request)

        # Handle creator-uploaded custom audio
        audio_status = process_surprise_audio(surprise, request)
        if audio_status == 'invalid_type':
            db.session.rollback()
            flash('Unsupported audio format! Please upload MP3, M4A, WAV, OGG, or AAC.', 'error')
            return redirect(url_for('surprise.edit_surprise', id=surprise.id))
        if audio_status == 'too_large':
            db.session.rollback()
            flash('Song file is too large! Please upload an audio file under 12 MB.', 'error')
            return redirect(url_for('surprise.edit_surprise', id=surprise.id))
        if surprise.music_track == 'uploaded_song' and not surprise.custom_audio and audio_status != 'saved':
            surprise.music_track = 'custom_song'
            flash('No custom song file was attached, so the default Birthday BGM was selected.', 'info')

        db.session.commit()

        if surprise.is_published:
            flash('Surprise card updated successfully! ✨', 'success')
            return redirect(url_for('surprise.success_page', slug=surprise.slug))
        else:
            flash('Draft updated successfully! 📝', 'success')
            return redirect(url_for('surprise.my_creations'))

    return render_template('editor.html', surprise=surprise, category=surprise.category)

@surprise_bp.route('/success/<slug>')
def success_page(slug):
    surprise = Surprise.query.filter_by(slug=slug).first_or_404()
    return render_template('success.html', surprise=surprise)

@surprise_bp.route('/dashboard')
def dashboard():
    user_id = session.get('user_id')
    if not user_id:
        return redirect(url_for('auth.login'))
    surprises = Surprise.query.filter_by(user_id=user_id).order_by(Surprise.created_at.desc()).all()
    return render_template('dashboard.html', surprises=surprises)

@surprise_bp.route('/my-creations')
def my_creations():
    user_id = session.get('user_id')
    if user_id:
        surprises = Surprise.query.filter_by(user_id=user_id).order_by(Surprise.created_at.desc()).all()
    else:
        # If guest, show recent surprises created in this session or all recent
        surprises = Surprise.query.order_by(Surprise.created_at.desc()).limit(10).all()
    return render_template('my_creations.html', surprises=surprises)

@surprise_bp.route('/delete/<int:id>', methods=['POST'])
def delete_surprise(id):
    surprise = Surprise.query.get_or_404(id)
    user_id = session.get('user_id')

    if surprise.user_id and surprise.user_id != user_id:
        flash('You do not have permission to delete this creation.', 'error')
        return redirect(url_for('surprise.my_creations'))

    db.session.delete(surprise)
    db.session.commit()
    flash('Surprise card deleted successfully.', 'success')
    return redirect(url_for('surprise.my_creations'))
