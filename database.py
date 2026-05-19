import sqlite3
import os


def init_db():
    conn = sqlite3.connect('ielts_platform.db')
    cursor = conn.cursor()

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            email TEXT,
            full_name TEXT,
            role TEXT NOT NULL DEFAULT 'student',
            additives TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS tests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            task1_image_filename TEXT,
            task1_prompt TEXT NOT NULL,
            task2_prompt TEXT NOT NULL,
            is_visible INTEGER DEFAULT 1
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            test_id INTEGER,
            task1_answer TEXT,
            task2_answer TEXT,
            task1_word_count INTEGER,
            task2_word_count INTEGER,
            time_spent_minutes INTEGER,
            submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id),
            FOREIGN KEY(test_id) REFERENCES tests(id)
        )
    ''')

    try:
        cursor.execute("INSERT INTO users (username, password, role, full_name) VALUES (?, ?, ?, ?)",
                       ('root', '1234', 'admin', 'System Administrator'))
        cursor.execute("""
            INSERT INTO tests (title, task1_prompt, task2_prompt, is_visible) 
            VALUES (?, ?, ?, ?)
        """, (
            'Practice Test 1',
            'The chart below shows the green energy consumption in three countries from 2015 to 2025. Summarize the information by selecting and reporting the main features, and make comparisons where relevant.',
            'Some people believe that university education should be free for everyone. To what extent do you agree or disagree? Give reasons for your answer and include any relevant examples from your own knowledge or experience.',
            1
        ))
    except sqlite3.IntegrityError:
        pass

    conn.commit()
    conn.close()
    print("Database initialized successfully!")


if __name__ == '__main__':
    init_db()
