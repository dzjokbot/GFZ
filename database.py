import sqlite3
import threading
from datetime import datetime

class Database:
    def __init__(self, db_name="bot_data.db"):
        self.db_name = db_name
        self.lock = threading.Lock()
        self.init_db()

    def init_db(self):
        with self.lock:
            conn = sqlite3.connect(self.db_name)
            cursor = conn.cursor()
            
            # Create users table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    first_name TEXT,
                    joined_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    is_blocked BOOLEAN DEFAULT 0
                )
            ''')
            
            # Create stats table (for daily tracking)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS stats (
                    date TEXT PRIMARY KEY,
                    searches INTEGER DEFAULT 0,
                    links_generated INTEGER DEFAULT 0
                )
            ''')
            
            conn.commit()
            conn.close()

    def add_user(self, user_id, username, first_name):
        with self.lock:
            try:
                conn = sqlite3.connect(self.db_name)
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT OR IGNORE INTO users (user_id, username, first_name)
                    VALUES (?, ?, ?)
                ''', (user_id, username, first_name))
                
                # Update user info if changed
                cursor.execute('''
                    UPDATE users 
                    SET username = ?, first_name = ?
                    WHERE user_id = ?
                ''', (username, first_name, user_id))
                
                conn.commit()
                conn.close()
                return True
            except Exception as e:
                print(f"Database Error (add_user): {e}")
                return False

    def get_all_users(self):
        with self.lock:
            conn = sqlite3.connect(self.db_name)
            cursor = conn.cursor()
            cursor.execute('SELECT user_id FROM users WHERE is_blocked = 0')
            users = [row[0] for row in cursor.fetchall()]
            conn.close()
            return users

    def get_users_count(self):
        with self.lock:
            conn = sqlite3.connect(self.db_name)
            cursor = conn.cursor()
            cursor.execute('SELECT COUNT(*) FROM users')
            count = cursor.fetchone()[0]
            conn.close()
            return count

    def increment_stat(self, stat_type):
        # stat_type: 'searches' or 'links_generated'
        today = datetime.now().strftime("%Y-%m-%d")
        with self.lock:
            conn = sqlite3.connect(self.db_name)
            cursor = conn.cursor()
            
            cursor.execute('INSERT OR IGNORE INTO stats (date) VALUES (?)', (today,))
            cursor.execute(f'UPDATE stats SET {stat_type} = {stat_type} + 1 WHERE date = ?', (today,))
            
            conn.commit()
            conn.close()

    def get_today_stats(self):
        today = datetime.now().strftime("%Y-%m-%d")
        with self.lock:
            conn = sqlite3.connect(self.db_name)
            cursor = conn.cursor()
            cursor.execute('SELECT searches, links_generated FROM stats WHERE date = ?', (today,))
            result = cursor.fetchone()
            conn.close()
            return result if result else (0, 0)
