from flask import Flask, render_template, session, redirect, url_for, request, jsonify, send_from_directory, render_template_string
from flask_socketio import SocketIO, emit
import os
from datetime import datetime
import random
import hashlib
import json

app = Flask(__name__)
app.secret_key = os.urandom(24)
socketio = SocketIO(app, cors_allowed_origins="*")

# File paths for persistent storage
DATA_FILE = 'data.json'

# In-memory storage
users = {}
worlds = {}
videos = {}
talks = {}
followers = {}
video_likes = {}
video_dislikes = {}
talk_likes = {}
talk_dislikes = {}
user_credentials = {}

def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def load_data():
    """Load all data from JSON file"""
    global users, worlds, videos, talks, followers, video_likes, video_dislikes, talk_likes, talk_dislikes, user_credentials

    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, 'r') as f:
                data = json.load(f)
                users = data.get('users', {})
                worlds = data.get('worlds', {})
                videos = data.get('videos', {})
                talks = data.get('talks', {})
                user_credentials = data.get('user_credentials', {})

                # Convert lists back to sets for followers and likes
                followers = {k: set(v) for k, v in data.get('followers', {}).items()}
                video_likes = {k: set(v) for k, v in data.get('video_likes', {}).items()}
                video_dislikes = {k: set(v) for k, v in data.get('video_dislikes', {}).items()}
                talk_likes = {k: set(v) for k, v in data.get('talk_likes', {}).items()}
                talk_dislikes = {k: set(v) for k, v in data.get('talk_dislikes', {}).items()}

            print("Data loaded successfully!")
        except Exception as e:
            print(f"Error loading data: {e}")
    else:
        print("No existing data file found. Starting fresh.")

def save_data():
    """Save all data to JSON file"""
    try:
        data = {
            'users': users,
            'worlds': worlds,
            'videos': videos,
            'talks': talks,
            'user_credentials': user_credentials,
            # Convert sets to lists for JSON serialization
            'followers': {k: list(v) for k, v in followers.items()},
            'video_likes': {k: list(v) for k, v in video_likes.items()},
            'video_dislikes': {k: list(v) for k, v in video_dislikes.items()},
            'talk_likes': {k: list(v) for k, v in talk_likes.items()},
            'talk_dislikes': {k: list(v) for k, v in talk_dislikes.items()}
        }

        with open(DATA_FILE, 'w') as f:
            json.dump(data, f, indent=2)
        print("Data saved successfully!")
    except Exception as e:
        print(f"Error saving data: {e}")

# Load data on startup
load_data()

@app.route('/logo.png')
def logo():
    return send_from_directory('.', 'logo.png')

@app.route('/favicon.ico')
def favicon():
    return send_from_directory('.', 'logo.png')

@app.route('/')
def index():
    video_id = request.args.get('video')
    try:
        with open('templates/index.html', 'r') as f:
            template_content = f.read()
        return render_template_string(template_content, session=session, video_id=video_id)
    except FileNotFoundError:
        return "Index template not found", 404

@app.route('/my_world')
def my_world():
    if 'user' not in session:
        return redirect('/login')
    try:
        with open('templates/my_world.html', 'r') as f:
            template_content = f.read()
        return render_template_string(template_content, session=session)
    except FileNotFoundError:
        return "My World template not found", 404

@app.route('/login')
def login():
    try:
        with open('templates/login.html', 'r') as f:
            template_content = f.read()
        return render_template_string(template_content)
    except FileNotFoundError:
        return "Login template not found", 404

@app.route('/api/login', methods=['POST'])
def api_login():
    data = request.json
    username = data.get('username', '').strip()
    password = data.get('password', '')

    if not username or not password:
        return jsonify({'error': 'Username and password required'}), 400

    password_hash = hash_password(password)

    if username in user_credentials:
        if user_credentials[username] == password_hash:
            # Login successful
            user_id = username
            session['user'] = {
                'id': user_id,
                'name': username,
                'email': f'{username}@under.local',
                'picture': f'https://ui-avatars.com/api/?name={username}&background=random'
            }
            return jsonify({'success': True})
        else:
            return jsonify({'error': 'Invalid password'}), 401
    else:
        return jsonify({'error': 'User not found'}), 404

@app.route('/api/register', methods=['POST'])
def api_register():
    data = request.json
    username = data.get('username', '').strip()
    password = data.get('password', '')

    if not username or not password:
        return jsonify({'error': 'Username and password required'}), 400

    if len(password) < 6:
        return jsonify({'error': 'Password must be at least 6 characters'}), 400

    if username in user_credentials:
        return jsonify({'error': 'Username already exists'}), 400

    # Register new user
    password_hash = hash_password(password)
    user_credentials[username] = password_hash

    user_id = username

    # Create user session
    session['user'] = {
        'id': user_id,
        'name': username,
        'email': f'{username}@under.local',
        'picture': f'https://ui-avatars.com/api/?name={username}&background=random'
    }

    # Auto-create user's world
    worlds[user_id] = {
        'id': user_id,
        'name': username,
        'owner': user_id,
        'owner_name': username,
        'owner_picture': session['user']['picture'],
        'created': datetime.now().isoformat()
    }
    followers[user_id] = set()
    videos[user_id] = []
    talks[user_id] = []

    # Save data after registration
    save_data()

    return jsonify({'success': True})

@app.route('/logout')
def logout():
    session.pop('user', None)
    return redirect('/')

@app.route('/api/upload_video', methods=['POST'])
def upload_video():
    if 'user' not in session:
        return jsonify({'error': 'Not logged in'}), 401

    data = request.json or {}
    world_id = data.get('world_id')

    if not world_id:
        return jsonify({'error': 'Missing world_id'}), 400

    if world_id not in videos:
        videos[world_id] = []

    video_id = f"video_{len(videos[world_id]) + 1}_{world_id}"
    video = {
        'id': video_id,
        'title': data.get('title', 'Untitled'),
        'url': data.get('url', ''),
        'uploader': session['user']['name'],
        'world_id': world_id,
        'uploaded': datetime.now().strftime('%b %d, %Y'),
        'views': random.randint(100, 10000)
    }
    videos[world_id].append(video)
    video_likes[video_id] = set()
    video_dislikes[video_id] = set()
    talks[video_id] = []

    # Save data after upload
    save_data()

    socketio.emit('new_video', {'world_id': world_id, 'video': video})
    return jsonify({'success': True})

@app.route('/api/for_you')
def for_you():
    all_videos = []
    for world_id, world_videos in videos.items():
        if world_id in worlds:
            for video in world_videos:
                all_videos.append({
                    **video,
                    'owner_name': worlds[world_id]['owner_name'],
                    'owner_picture': worlds[world_id]['owner_picture']
                })
    random.shuffle(all_videos)
    return jsonify({'videos': all_videos})

@app.route('/api/video/<video_id>')
def get_video(video_id):
    for world_id, world_videos in videos.items():
        for video in world_videos:
            if video['id'] == video_id:
                return jsonify({
                    **video,
                    'owner_name': worlds[world_id]['owner_name'],
                    'owner_picture': worlds[world_id]['owner_picture'],
                    'followers': len(followers.get(world_id, set())),
                    'likes': len(video_likes.get(video_id, set())),
                    'dislikes': len(video_dislikes.get(video_id, set()))
                })
    return jsonify({'error': 'Not found'}), 404

@app.route('/api/video/<video_id>/talks')
def get_video_talks(video_id):
    video_talks = talks.get(video_id, [])
    return jsonify({'talks': video_talks})

@app.route('/api/like_video', methods=['POST'])
def like_video():
    if 'user' not in session:
        return jsonify({'error': 'Not logged in'}), 401

    data = request.json or {}
    video_id = data.get('video_id')
    user_id = session['user']['id']

    if not video_id:
        return jsonify({'error': 'Missing video_id'}), 400

    if video_id not in video_likes:
        video_likes[video_id] = set()
    if video_id not in video_dislikes:
        video_dislikes[video_id] = set()

    video_dislikes[video_id].discard(user_id)
    video_likes[video_id].add(user_id)

    save_data()

    socketio.emit('video_like_update', {
        'video_id': video_id,
        'likes': len(video_likes[video_id]),
        'dislikes': len(video_dislikes[video_id])
    })
    return jsonify({'success': True})

@app.route('/api/dislike_video', methods=['POST'])
def dislike_video():
    if 'user' not in session:
        return jsonify({'error': 'Not logged in'}), 401

    data = request.json or {}
    video_id = data.get('video_id')
    user_id = session['user']['id']

    if not video_id:
        return jsonify({'error': 'Missing video_id'}), 400

    if video_id not in video_likes:
        video_likes[video_id] = set()
    if video_id not in video_dislikes:
        video_dislikes[video_id] = set()

    video_likes[video_id].discard(user_id)
    video_dislikes[video_id].add(user_id)

    save_data()

    socketio.emit('video_like_update', {
        'video_id': video_id,
        'likes': len(video_likes[video_id]),
        'dislikes': len(video_dislikes[video_id])
    })
    return jsonify({'success': True})

@app.route('/api/follow', methods=['POST'])
def follow():
    if 'user' not in session:
        return jsonify({'error': 'Not logged in'}), 401

    data = request.json or {}
    world_id = data.get('world_id')

    if not world_id:
        return jsonify({'error': 'Missing world_id'}), 400

    if world_id not in followers:
        return jsonify({'error': 'World not found'}), 404

    followers[world_id].add(session['user']['id'])

    save_data()

    socketio.emit('follower_update', {
        'world_id': world_id,
        'count': len(followers[world_id])
    })
    return jsonify({'success': True})

@app.route('/api/add_talk', methods=['POST'])
def add_talk():
    if 'user' not in session:
        return jsonify({'error': 'Not logged in'}), 401

    data = request.json or {}
    video_id = data.get('video_id')

    if not video_id:
        return jsonify({'error': 'Missing video_id'}), 400

    if video_id not in talks:
        talks[video_id] = []

    talk_id = f"talk_{len(talks[video_id]) + 1}_{video_id}"
    talk = {
        'id': talk_id,
        'author': session['user']['name'],
        'author_picture': session['user']['picture'],
        'text': data.get('text', ''),
        'time': datetime.now().strftime('%H:%M'),
        'likes': 0,
        'dislikes': 0
    }
    talks[video_id].append(talk)
    talk_likes[talk_id] = set()
    talk_dislikes[talk_id] = set()

    save_data()

    socketio.emit('new_talk', {'video_id': video_id, 'talk': talk})
    return jsonify({'success': True})

@app.route('/api/like_talk', methods=['POST'])
def like_talk():
    if 'user' not in session:
        return jsonify({'error': 'Not logged in'}), 401

    data = request.json or {}
    talk_id = data.get('talk_id')
    user_id = session['user']['id']

    if not talk_id:
        return jsonify({'error': 'Missing talk_id'}), 400

    if talk_id not in talk_likes:
        talk_likes[talk_id] = set()
    if talk_id not in talk_dislikes:
        talk_dislikes[talk_id] = set()

    talk_dislikes[talk_id].discard(user_id)
    talk_likes[talk_id].add(user_id)

    video_id = data.get('video_id')
    for talk in talks.get(video_id, []):
        if talk['id'] == talk_id:
            talk['likes'] = len(talk_likes[talk_id])
            talk['dislikes'] = len(talk_dislikes[talk_id])

    save_data()

    return jsonify({'success': True})

@app.route('/api/dislike_talk', methods=['POST'])
def dislike_talk():
    if 'user' not in session:
        return jsonify({'error': 'Not logged in'}), 401

    data = request.json or {}
    talk_id = data.get('talk_id')
    user_id = session['user']['id']

    if not talk_id:
        return jsonify({'error': 'Missing talk_id'}), 400

    if talk_id not in talk_likes:
        talk_likes[talk_id] = set()
    if talk_id not in talk_dislikes:
        talk_dislikes[talk_id] = set()

    talk_likes[talk_id].discard(user_id)
    talk_dislikes[talk_id].add(user_id)

    video_id = data.get('video_id')
    for talk in talks.get(video_id, []):
        if talk['id'] == talk_id:
            talk['likes'] = len(talk_likes[talk_id])
            talk['dislikes'] = len(talk_dislikes[talk_id])

    save_data()

    return jsonify({'success': True})

@app.route('/api/search')
def search():
    query = request.args.get('q', '').lower()
    all_videos = []
    for world_id, world_videos in videos.items():
        if world_id in worlds:
            for video in world_videos:
                if query in video['title'].lower() or query in worlds[world_id]['owner_name'].lower():
                    all_videos.append({
                        **video,
                        'owner_name': worlds[world_id]['owner_name'],
                        'owner_picture': worlds[world_id]['owner_picture']
                    })
    return jsonify({'videos': all_videos})

@app.route('/api/my_world')
def get_my_world():
    if 'user' not in session:
        return jsonify({'error': 'Not logged in'}), 401

    user_id = session['user']['id']

    return jsonify({
        'followers': len(followers.get(user_id, set())),
        'videos': videos.get(user_id, [])
    })

@app.route('/api/worlds')
def get_worlds():
    world_list = []
    for wid, world in worlds.items():
        world_list.append({
            'id': wid,
            'name': world['name'],
            'owner_name': world['owner_name'],
            'owner_picture': world['owner_picture'],
            'followers': len(followers.get(wid, set())),
            'videos': videos.get(wid, []),
            'talks': talks.get(wid, [])[-10:]
        })
    return jsonify({'worlds': world_list})

if __name__ == '__main__':
    socketio.run(app, debug=True, host='0.0.0.0', port=5000, allow_unsafe_werkzeug=True)