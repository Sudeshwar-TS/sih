# ...existing code...
# app.py - unified Flask app with Postgres metadata (SQLAlchemy) + simple user roles
import os
import time
import json
import subprocess
import shutil
import argparse
from datetime import datetime
from pathlib import Path

from flask import (
    Flask, render_template, redirect, url_for, request, jsonify,
    send_file, abort, session, flash
)


# Gemini AI imports
from google import genai
from google.genai import types

# Supabase imports
from supabase import create_client, Client

# --- Supabase config ---
SUPABASE_URL = os.environ.get("SUPABASE_URL", "https://kshmijsooypodvicxphy.supabase.co")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImtzaG1panNvb3lwb2R2aWN4cGh5Iiwicm9sZSI6ImFub24iLCJpYXQiOjE3NTg1MjU0OTAsImV4cCI6MjA3NDEwMTQ5MH0.s2pjLdHR45EzhKFP6RSuuj0vVrJ5bq58flztCDT1Ls0")
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

# Gemini API key (for demo; in production use env var or config)
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "AIzaSyDoavSLxCsY5zuFpD73uLRg4ueowYGp9qI")

def gemini_generate(prompt: str) -> str:
    """
    Generates a response from the Gemini API for the given prompt.
    Returns the response as a string.
    """
    client = genai.Client(api_key=GEMINI_API_KEY)
    model = "gemini-1.5-flash"
    contents = [
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=prompt)],
        ),
    ]
    response = ""
    for chunk in client.models.generate_content_stream(
        model=model,
        contents=contents,
    ):
        if (
            chunk.candidates
            and chunk.candidates[0].content
            and chunk.candidates[0].content.parts
        ):
            response += chunk.text
    return response
from werkzeug.utils import secure_filename

# SQLAlchemy imports
from sqlalchemy import create_engine, Column, Integer, String, Boolean, DateTime
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.exc import IntegrityError

# --------------------------
# App config
# --------------------------

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET", "change-this-secret")

# Upload token (simple protection for demo)
app.config['UPLOAD_TOKEN'] = os.environ.get('UPLOAD_TOKEN', 'dev-upload-token')

# Directories
ROOT = Path(app.root_path)

# --------------------------
# AI Chatbot API endpoint (Gemini)
# --------------------------
@app.route('/api/ai-chat', methods=['POST'])
def api_ai_chat():
    data = request.get_json(force=True)
    prompt = (data.get('prompt') or '').strip()
    if not prompt:
        return jsonify({'ok': False, 'error': 'No prompt provided'}), 400
    try:
        response = gemini_generate(prompt)
        return jsonify({'ok': True, 'response': response})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500
UPLOAD_DIR = ROOT / 'uploads'
RECORDINGS_DIR = ROOT / 'static' / 'recordings'
TMP_DIR = ROOT / 'tmp'
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)
TMP_DIR.mkdir(parents=True, exist_ok=True)

# --------------------------
# SQLAlchemy DB integration
# --------------------------
# Use DATABASE_URL env var; fallback to local default (dev only)
DATABASE_URL = os.environ.get('DATABASE_URL') or 'postgresql+psycopg2://classroom_user:strongpassword@localhost:5432/classroom_db'

# If you don't have Postgres available for quick local dev, you can set:
# export DATABASE_URL="sqlite:///local_dev.db"
engine = create_engine(DATABASE_URL, echo=False, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()

class Lecture(Base):
    __tablename__ = 'lectures'
    id = Column(String, primary_key=True, index=True)         # lecture id, e.g., lec-123
    title = Column(String, nullable=True)
    uploaded_by = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    chunk_count = Column(Integer, default=0)
    chunks = Column(JSONB, default=[])                       # list of {index, filename, size}
    public = Column(Boolean, default=False)

class User(Base):
    __tablename__ = 'users'
    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String, unique=True, nullable=False, index=True)
    role = Column(String, nullable=False, default='student')  # 'student' or 'faculty'
    created_at = Column(DateTime, default=datetime.utcnow)

def init_db():
    """Create tables if they do not exist (dev convenience)."""
    Base.metadata.create_all(bind=engine)

# --------------------------
# Utility helpers
# --------------------------
def require_upload_token(req) -> bool:
    """Check for upload token in header/form/query (demo-only)."""
    token = (
        req.headers.get('X-Upload-Token')
        or req.form.get('upload_token')
        or req.args.get('upload_token')
    )
    return token == app.config['UPLOAD_TOKEN']

def lecture_path(lecture_id: str) -> str:
    p = RECORDINGS_DIR / lecture_id
    return str(p)

def get_db():
    return SessionLocal()

def get_user_from_db(username: str):
    db = get_db()
    try:
        return db.query(User).filter(User.username == username).first()
    finally:
        db.close()

def ensure_user(username: str, role: str = 'student'):
    """
    Ensure a user record exists in DB and return it.
    For demo only (no passwords). In production replace with proper auth.
    """
    db = get_db()
    try:
        user = db.query(User).filter(User.username == username).first()
        if user:
            # update role if changed
            if user.role != role:
                user.role = role
                db.add(user)
                db.commit()
            return user
        user = User(username=username, role=role)
        db.add(user)
        db.commit()
        db.refresh(user)
        return user
    except IntegrityError:
        db.rollback()
        return db.query(User).filter(User.username == username).first()
    finally:
        db.close()

# --------------------------
# UI routes (existing templates assumed present)
# --------------------------
@app.route('/')
@app.route('/dashboard')
def dashboard():
    # if logged in, show dashboard with role context
    if session.get('username'):
        return render_template('main_learning_dashboard_1.html', username=session.get('username'), role=session.get('role'))
    return render_template('main_learning_dashboard_1.html')

@app.route('/dashboard2')
def dashboard2():
    return render_template('main_learning_dashboard_2.html')

@app.route('/course/<int:course_id>')
@app.route('/course/<course_name>')
def course_details(course_id=None, course_name=None):
    return render_template('course_details_screen.html')

@app.route('/lesson/<int:lesson_id>')
@app.route('/lesson/<lesson_name>')
def lesson_player(lesson_id=None, lesson_name=None):
    return render_template('lesson_player.html')

@app.route('/settings')
def settings():
    return render_template('settings_and_profile.html')

@app.route('/profile')
def profile():
    return redirect(url_for('settings'))

@app.route('/offline')
def offline_content():
    return render_template('offline_content_management.html')

@app.route('/p2p')
@app.route('/sharing')
def p2p_sharing():
    return render_template('p2p_file_sharing.html')

@app.route('/ai-tutor')
@app.route('/ai-chat')
def ai_chat():
    return render_template('ai_chat-assistant.html')

# Faculty folder
@app.route('/faculty')
def faculty_page():
    return render_template('faculty/index.html')

@app.route('/faculty/profile')
def faculty_profile():
    profile = {
        "name": "Dr. Sudeshwar",
        "email": "sudeshwar@example.com",
        "role": "Faculty",
        "avatar_url": "/static/images/faculty_avatar.png"
    }
    return render_template('faculty/profile.html', profile=profile)

@app.route('/webrtc')
def webrtc_page():
    return render_template('webrtc_audio.html')

# --------------------------
# Simple role-based auth (session) endpoints
# --------------------------
@app.route('/login', methods=['GET', 'POST'])
def login():
    """
    Login page for demo. You provide a username and role (student/faculty).
    User records are stored/updated in DB for metadata.
    """
    if request.method == 'POST':
        username = (request.form.get('username') or '').strip()
        role = (request.form.get('role') or '').strip().lower()
        if not username:
            flash('Enter username', 'warning')
            return redirect(url_for('login'))
        if role not in ('student', 'faculty'):
            flash('Select student or faculty', 'warning')
            return redirect(url_for('login'))
        # ensure DB record exists
        ensure_user(username, role)
        session['username'] = username
        session['role'] = role
        flash(f'Logged in as {username} ({role})', 'success')
        return redirect(url_for('dashboard'))
    # GET
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out', 'info')
    return redirect(url_for('dashboard'))

@app.route('/switch-role')
def switch_role():
    if not session.get('username'):
        flash('Login first', 'info')
        return redirect(url_for('login'))
    new_role = (request.args.get('role') or '').lower()
    if new_role not in ('student', 'faculty'):
        flash("Role must be 'student' or 'faculty'", 'warning')
        return redirect(url_for('dashboard'))
    # update DB and session
    ensure_user(session['username'], new_role)
    session['role'] = new_role
    flash(f'Role switched to {new_role}', 'success')
    return redirect(url_for('dashboard'))

# Example role-specific shortcuts
@app.route('/student/courses')
def student_courses():
    if session.get('role') != 'student':
        flash('Access denied: students only', 'danger')
        return redirect(url_for('dashboard'))
    sample_courses = ["Math 101", "History 201", "CS 150"]
    return render_template('dashboard_student.html', username=session.get('username'), courses=sample_courses)

@app.route('/faculty/manage')
def faculty_manage():
    if session.get('role') != 'faculty':
        flash('Access denied: faculty only', 'danger')
        return redirect(url_for('dashboard'))
    sample_classes = ["CS 150 - Section A", "AI Seminar"]
    return render_template('dashboard_faculty.html', username=session.get('username'), classes=sample_classes)

# --------------------------
# API endpoints (Postgres-backed + recordings)
# --------------------------
@app.route('/api/courses')
def api_courses():
    courses = [
        {"id": 1, "name": "Mathematics 101", "instructor": "Dr. Smith", "lessons": 12, "progress": 30},
        {"id": 2, "name": "Science Fundamentals", "instructor": "Dr. Johnson", "lessons": 10, "progress": 60},
        {"id": 3, "name": "World History", "instructor": "Dr. Davis", "lessons": 15, "progress": 20}
    ]
    return jsonify(courses)

@app.route('/api/lessons/<int:course_id>')
def api_lessons(course_id):
    lessons = [
        {"id": 1, "title": "Introduction to Physics", "duration": "12:34", "status": "completed"},
        {"id": 2, "title": "Kinematics", "duration": "15:02", "status": "completed"},
        {"id": 3, "title": "Newton's Laws", "duration": "21:15", "status": "available"}
    ]
    return jsonify(lessons)

@app.route('/api/lectures')
def list_lectures():
    db = get_db()
    try:
        rows = db.query(Lecture).order_by(Lecture.created_at.desc()).all()
        out = []
        for r in rows:
            out.append({
                'id': r.id,
                'title': r.title,
                'uploaded_by': r.uploaded_by,
                'chunk_count': r.chunk_count,
                'created_at': r.created_at.isoformat() if r.created_at else None,
                'metadataUrl': f'/api/lecture/{r.id}/chunks',
                'downloadUrl': f'/download/{r.id}.zip'
            })
        return jsonify(out)
    finally:
        db.close()

@app.route('/api/lecture/<lecture_id>/chunks')
def lecture_chunks(lecture_id):
    db = get_db()
    try:
        lec = db.query(Lecture).filter(Lecture.id == lecture_id).first()
        if not lec:
            return jsonify({'ok': False, 'error': 'not found'}), 404
        return jsonify({'ok': True, 'lecture': lec.id, 'title': lec.title, 'chunks': lec.chunks})
    finally:
        db.close()

# --------------------------
# Upload endpoint + ffmpeg chunking (stores files locally + saves metadata in Postgres)
# --------------------------
@app.route('/upload', methods=['POST'])
def upload():
    """
    Accepts multipart/form-data with 'file' and optional 'lectureId','title','upload_token'.
    Requires upload token to match app.config['UPLOAD_TOKEN'].
    Re-encodes to Opus & segments into 3-minute chunks using ffmpeg (must be installed).
    """
    if not require_upload_token(request):
        return jsonify({'ok': False, 'error': 'missing or invalid upload token'}), 401

    f = request.files.get('file')
    if not f:
        return jsonify({'ok': False, 'error': 'no file provided'}), 400

    lecture_id = request.form.get('lectureId') or f'lec-{int(time.time())}'
    safe_name = secure_filename(f.filename) or f'upload-{int(time.time())}'

    # Save uploaded file temporarily
    saved_path = UPLOAD_DIR / safe_name
    try:
        f.save(str(saved_path))
    except Exception as e:
        return jsonify({'ok': False, 'error': f'Failed to save file: {str(e)}'}), 500

    # Prepare temp output dir for chunking
    outdir = Path(lecture_path(lecture_id))
    outdir.mkdir(parents=True, exist_ok=True)

    # ffmpeg command: re-encode to opus and split into 180s chunks
    try:
        cmd = [
            'ffmpeg', '-y', '-i', str(saved_path),
            '-vn', '-c:a', 'libopus', '-b:a', '64k',
            '-f', 'segment', '-segment_time', '180',
            str(outdir / 'chunk_%03d.opus')
        ]
        subprocess.check_call(cmd)
    except subprocess.CalledProcessError as e:
        return jsonify({'ok': False, 'error': f'ffmpeg failed: {str(e)}'}), 500
    except FileNotFoundError:
        return jsonify({'ok': False, 'error': 'ffmpeg not found on server. Install ffmpeg.'}), 500

    # Upload each chunk to Supabase Storage and build metadata
    try:
        files = sorted([fn for fn in os.listdir(outdir) if fn.endswith('.opus')])
        metadata = {'lectureId': lecture_id, 'title': request.form.get('title') or lecture_id, 'chunks': []}
        bucket = 'recordings'
        for i, fn in enumerate(files):
            full = outdir / fn
            supa_path = f'{lecture_id}/{fn}'
            # Upload to Supabase Storage
            with open(full, 'rb') as chunk_file:
                supabase.storage.from_(bucket).upload(supa_path, chunk_file, upsert=True)
            # Get public URL
            public_url = supabase.storage.from_(bucket).get_public_url(supa_path)
            metadata['chunks'].append({
                'index': i,
                'filename': public_url,
                'remote_path': supa_path,
                'size': os.path.getsize(full)
            })
        # Optionally, upload metadata.json as well
        meta_path = outdir / 'metadata.json'
        with open(meta_path, 'w', encoding='utf-8') as wf:
            json.dump(metadata, wf, ensure_ascii=False, indent=2)
        with open(meta_path, 'rb') as wf:
            supabase.storage.from_(bucket).upload(f'{lecture_id}/metadata.json', wf, upsert=True)
    except Exception as e:
        return jsonify({'ok': False, 'error': f'Supabase upload/metadata failed: {str(e)}'}), 500

    # Persist metadata to DB
    db = get_db()
    try:
        lec = Lecture(
            id=lecture_id,
            title=metadata.get('title', lecture_id),
            uploaded_by=request.form.get('uploaded_by') or 'faculty-unknown',
            chunk_count=len(metadata['chunks']),
            chunks=metadata['chunks'],
            public=False
        )
        db.add(lec)
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.query(Lecture).filter(Lecture.id == lecture_id).first()
        if existing:
            existing.title = metadata.get('title', lecture_id)
            existing.chunk_count = len(metadata['chunks'])
            existing.chunks = metadata['chunks']
            db.add(existing)
            db.commit()
    finally:
        db.close()

    return jsonify({'ok': True, 'lectureId': lecture_id})

# --------------------------
# Download lecture as zip
# --------------------------
import io
import zipfile

@app.route('/download/<lecture_id>.zip')
def download_lecture_zip(lecture_id):
    """
    Download all chunks for a lecture as a zip, streaming from Supabase Storage.
    """
    # Fetch metadata.json from Supabase
    bucket = 'recordings'
    meta_path = f'{lecture_id}/metadata.json'
    try:
        meta_resp = supabase.storage.from_(bucket).download(meta_path)
        metadata = json.loads(meta_resp.decode('utf-8'))
    except Exception as e:
        return abort(404, description=f"Metadata not found in Supabase: {e}")

    # Prepare in-memory zip
    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for chunk in metadata.get('chunks', []):
            remote_path = chunk['remote_path']
            try:
                file_resp = supabase.storage.from_(bucket).download(remote_path)
                zipf.writestr(remote_path.split('/')[-1], file_resp)
            except Exception as e:
                continue  # skip missing files
    zip_buffer.seek(0)
    return send_file(zip_buffer, as_attachment=True, download_name=f'{lecture_id}.zip', mimetype='application/zip')

# --------------------------
# Health endpoint
# --------------------------
@app.route('/health')
def health():
    return jsonify({
        'status': 'ok',
        'uploads_dir': str(UPLOAD_DIR),
        'recordings_dir': str(RECORDINGS_DIR),
        'db_url': DATABASE_URL
    })

# --------------------------
# Inject current year into templates
# --------------------------
@app.context_processor
def inject_current_year():
    return {'current_year': datetime.utcnow().year}

# --------------------------
# Run
# --------------------------
if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="0.0.0.0", help="Host to bind to (0.0.0.0 for LAN)")
    parser.add_argument("--port", default=5000, type=int, help="Port")
    parser.add_argument("--init-db", action="store_true", help="Create DB tables then exit")
    args = parser.parse_args()

    if args.init_db:
        init_db()
        print("DB initialized.")
        exit(0)

    # create DB tables (dev convenience)
    init_db()
    # For development only. Change debug and host for production usage.
    app.run(debug=True, host=args.host, port=args.port)
