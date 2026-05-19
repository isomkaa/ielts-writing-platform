from flask import Flask, render_template, request, redirect, url_for, session, jsonify
import sqlite3
import os
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = 'super_secret_ielts_key_2024'

UPLOAD_FOLDER = 'static/uploads'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024  # 5MB max

os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def get_db_connection():
    conn = sqlite3.connect('ielts_platform.db')
    conn.row_factory = sqlite3.Row
    return conn


@app.context_processor
def inject_user():
    return dict(
        is_logged_in='user_id' in session,
        role=session.get('role'),
        username=session.get('username')
    )


@app.route('/')
def home():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    if session.get('role') == 'admin':
        return redirect(url_for('admin_dashboard'))
    return redirect(url_for('student_dashboard'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        conn = get_db_connection()
        user = conn.execute('SELECT * FROM users WHERE username = ? AND password = ?',
                            (username, password)).fetchone()
        conn.close()
        if user:
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']
            return redirect(url_for('home'))
        else:
            error = 'Invalid username or password'
    return render_template('login.html', error=error)


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


# ── Student Routes ──────────────────────────────────────────────────────────

@app.route('/dashboard')
def student_dashboard():
    if session.get('role') != 'student':
        return redirect(url_for('login'))
    conn = get_db_connection()
    tests = conn.execute('SELECT * FROM tests WHERE is_visible = 1').fetchall()
    submissions = conn.execute('''
        SELECT s.*, t.title as test_title 
        FROM submissions s JOIN tests t ON s.test_id = t.id
        WHERE s.user_id = ?
        ORDER BY s.submitted_at DESC
    ''', (session['user_id'],)).fetchall()
    conn.close()
    return render_template('student_dashboard.html', tests=tests, submissions=submissions)


@app.route('/profile', methods=['GET', 'POST'])
def profile():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    conn = get_db_connection()
    message = None
    error = None
    if request.method == 'POST':
        full_name = request.form.get('full_name', '')
        email = request.form.get('email', '')
        new_password = request.form.get('new_password', '')
        current_password = request.form.get('current_password', '')

        user = conn.execute('SELECT * FROM users WHERE id = ?', (session['user_id'],)).fetchone()
        if current_password and user['password'] != current_password:
            error = 'Current password is incorrect'
        else:
            if new_password:
                conn.execute('UPDATE users SET full_name=?, email=?, password=? WHERE id=?',
                             (full_name, email, new_password, session['user_id']))
            else:
                conn.execute('UPDATE users SET full_name=?, email=? WHERE id=?',
                             (full_name, email, session['user_id']))
            conn.commit()
            message = 'Profile updated successfully!'

    user = conn.execute('SELECT * FROM users WHERE id = ?', (session['user_id'],)).fetchone()
    stats = conn.execute('''
        SELECT COUNT(*) as total, 
               AVG(time_spent_minutes) as avg_time,
               AVG(task1_word_count) as avg_t1,
               AVG(task2_word_count) as avg_t2
        FROM submissions WHERE user_id = ?
    ''', (session['user_id'],)).fetchone()
    conn.close()
    return render_template('profile.html', user=user, stats=stats, message=message, error=error)


@app.route('/test/<int:test_id>', methods=['GET', 'POST'])
def take_test(test_id):
    if session.get('role') != 'student':
        return redirect(url_for('login'))
    conn = get_db_connection()
    test = conn.execute('SELECT * FROM tests WHERE id = ?', (test_id,)).fetchone()
    conn.close()
    if not test:
        return "Test not found", 404
    # Task 1 page (GET) or submission
    return render_template('exam_task1.html', test=test)


@app.route('/test/<int:test_id>/task2', methods=['GET', 'POST'])
def take_test_task2(test_id):
    if session.get('role') != 'student':
        return redirect(url_for('login'))
    # Save task1 answer in session temporarily
    if request.method == 'POST':
        session['task1_answer'] = request.form.get('task1_answer', '')
        session['time_left_task1'] = int(request.form.get('time_left', 1800))
    conn = get_db_connection()
    test = conn.execute('SELECT * FROM tests WHERE id = ?', (test_id,)).fetchone()
    conn.close()
    return render_template('exam_task2.html', test=test,
                           time_left=session.get('time_left_task1', 1800))


@app.route('/test/<int:test_id>/submit', methods=['POST'])
def submit_test(test_id):
    if session.get('role') != 'student':
        return redirect(url_for('login'))
    task1_ans = session.pop('task1_answer', '')
    task2_ans = request.form.get('task2_answer', '')
    t1_count = len(task1_ans.split()) if task1_ans.strip() else 0
    t2_count = len(task2_ans.split()) if task2_ans.strip() else 0

    time_left = int(request.form.get('time_left', 0))
    time_spent_mins = max(1, 60 - (time_left // 60))

    conn = get_db_connection()
    conn.execute('''
        INSERT INTO submissions (user_id, test_id, task1_answer, task2_answer,
                                  task1_word_count, task2_word_count, time_spent_minutes)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (session['user_id'], test_id, task1_ans, task2_ans, t1_count, t2_count, time_spent_mins))
    conn.commit()
    conn.close()
    session.pop('time_left_task1', None)
    return redirect(url_for('submission_success'))


@app.route('/submitted')
def submission_success():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('submitted.html')


# ── Admin Routes ─────────────────────────────────────────────────────────────

@app.route('/admin')
def admin_dashboard():
    if session.get('role') != 'admin':
        return "Access Denied", 403
    conn = get_db_connection()
    users = conn.execute("SELECT * FROM users WHERE role = 'student' ORDER BY created_at DESC").fetchall()
    tests = conn.execute("SELECT * FROM tests ORDER BY id DESC").fetchall()
    submissions = conn.execute('''
        SELECT s.*, u.username, t.title as test_title 
        FROM submissions s 
        JOIN users u ON s.user_id = u.id
        JOIN tests t ON s.test_id = t.id
        ORDER BY s.submitted_at DESC
    ''').fetchall()
    stats = conn.execute('''
        SELECT COUNT(DISTINCT user_id) as active_students,
               COUNT(*) as total_submissions,
               AVG(time_spent_minutes) as avg_time,
               AVG(task1_word_count + task2_word_count) as avg_words
        FROM submissions
    ''').fetchone()
    conn.close()
    return render_template('admin_dashboard.html',
                           users=users, tests=tests,
                           submissions=submissions, stats=stats)


@app.route('/admin/add-user', methods=['POST'])
def add_user():
    if session.get('role') != 'admin':
        return "Unauthorized", 403
    conn = get_db_connection()
    try:
        conn.execute(
            'INSERT INTO users (username, password, email, full_name, role, additives) VALUES (?, ?, ?, ?, ?, ?)',
            (request.form['username'], request.form['password'],
             request.form.get('email', ''), request.form.get('full_name', ''),
             'student', request.form.get('additives', '')))
        conn.commit()
    except sqlite3.IntegrityError:
        return "Username already exists", 400
    finally:
        conn.close()
    return redirect(url_for('admin_dashboard') + '#users')


@app.route('/admin/edit-user/<int:user_id>', methods=['POST'])
def edit_user(user_id):
    if session.get('role') != 'admin':
        return "Unauthorized", 403
    conn = get_db_connection()
    conn.execute('''UPDATE users SET full_name=?, email=?, password=?, additives=? WHERE id=?''',
                 (request.form.get('full_name', ''), request.form.get('email', ''),
                  request.form['password'], request.form.get('additives', ''), user_id))
    conn.commit()
    conn.close()
    return redirect(url_for('admin_dashboard') + '#users')


@app.route('/admin/delete-user/<int:user_id>')
def delete_user(user_id):
    if session.get('role') != 'admin':
        return "Unauthorized", 403
    conn = get_db_connection()
    conn.execute('DELETE FROM submissions WHERE user_id = ?', (user_id,))
    conn.execute('DELETE FROM users WHERE id = ?', (user_id,))
    conn.commit()
    conn.close()
    return redirect(url_for('admin_dashboard') + '#users')


@app.route('/admin/add-test', methods=['POST'])
def add_test():
    if session.get('role') != 'admin':
        return "Unauthorized", 403
    image_filename = None
    if 'task1_image' in request.files:
        file = request.files['task1_image']
        if file and file.filename and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            image_filename = filename

    conn = get_db_connection()
    conn.execute(
        'INSERT INTO tests (title, task1_image_filename, task1_prompt, task2_prompt, is_visible) VALUES (?, ?, ?, ?, ?)',
        (request.form['title'], image_filename,
         request.form['task1_prompt'], request.form['task2_prompt'],
         1 if request.form.get('is_visible') else 0))
    conn.commit()
    conn.close()
    return redirect(url_for('admin_dashboard') + '#tests')


@app.route('/admin/toggle-test/<int:test_id>')
def toggle_test(test_id):
    if session.get('role') != 'admin':
        return "Unauthorized", 403
    conn = get_db_connection()
    conn.execute('UPDATE tests SET is_visible = 1 - is_visible WHERE id = ?', (test_id,))
    conn.commit()
    conn.close()
    return redirect(url_for('admin_dashboard') + '#tests')


@app.route('/admin/delete-test/<int:test_id>')
def delete_test(test_id):
    if session.get('role') != 'admin':
        return "Unauthorized", 403
    conn = get_db_connection()
    conn.execute('DELETE FROM submissions WHERE test_id = ?', (test_id,))
    conn.execute('DELETE FROM tests WHERE id = ?', (test_id,))
    conn.commit()
    conn.close()
    return redirect(url_for('admin_dashboard') + '#tests')


@app.route('/admin/delete-submission/<int:sub_id>')
def delete_submission(sub_id):
    if session.get('role') != 'admin':
        return "Unauthorized", 403
    conn = get_db_connection()
    conn.execute('DELETE FROM submissions WHERE id = ?', (sub_id,))
    conn.commit()
    conn.close()
    return redirect(url_for('admin_dashboard') + '#submissions')


if __name__ == '__main__':
    from database import init_db
    init_db()
    app.run(debug=True, port=5000)
