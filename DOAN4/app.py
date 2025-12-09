import pandas as pd
import numpy as np
import re, os, logging, requests, traceback, threading
import mysql.connector
import unicodedata
from mysql.connector.errors import IntegrityError
from werkzeug.security import generate_password_hash,check_password_hash
from flask import Flask, request, jsonify, render_template, session, url_for, redirect
from flask_session import Session
from sqlalchemy import create_engine,text
import random, time
from datetime import date
from werkzeug.utils import secure_filename
from datetime import datetime
from flask_mail import Message, Mail
import qrcode
import io
import base64
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from functools import lru_cache
from scipy.sparse import csr_matrix
from sklearn.decomposition import TruncatedSVD
from sentence_transformers import SentenceTransformer, util
import torch
import faiss
from collections import OrderedDict

MODEL_PATH = "models/svd_model.pkl"
COUNT_PATH = "models/last_training_count.txt"
KNN_MODEL_PATH = "models/knn_model.pkl"
KNN_COUNT_PATH = "models/last_training_count_knn.txt"
RETRAIN_THRESHOLD = 50

EMAIL_SENDER = "lequocdai1082004@gmail.com"
EMAIL_PASSWORD = "kgdreyrewyvrynno"
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587

app = Flask(__name__, template_folder='templates')
app.config["SESSION_TYPE"] = "filesystem"
app.config["SECRET_KEY"] = "supersecretkey"
app.config["SESSION_PERMANENT"] = False
Session(app)

app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587   # TLS
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = 'lequocdai1082004@gmail.com'
app.config['MAIL_PASSWORD'] = 'kgdreyrewyvrynno'
app.config['MAIL_DEFAULT_SENDER'] = ('Movie System', 'lequocdai1082004@gmail.com')
mail = Mail(app)


POSTER_FOLDER = 'static/posters'
VIDEO_FOLDER = 'static/movies'
ALLOWED_IMAGE_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
ALLOWED_VIDEO_EXTENSIONS = {'mp4', 'avi', 'mov', 'mkv'}

app.config['POSTER_FOLDER'] = POSTER_FOLDER
app.config['VIDEO_FOLDER'] = VIDEO_FOLDER

def allowed_file(filename, allowed_set):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in allowed_set

TMDB_API_KEY = "aa4569b576f6db853f92b5ceab99a2e5"
TMDB_BASE_URL = "https://api.themoviedb.org/3"
TMDB_IMAGE_BASE = "https://image.tmdb.org/t/p/w500"
PLACEHOLDER = "https://via.placeholder.com/200x280?text=No+Image"

poster_cache = {}

def get_db_connection():
    try:
        conn = mysql.connector.connect(
            host="localhost",
            user="lequocdai",
            password="",
            database="movies_recommendation",
        )
        print("✅ Kết nối MySQL thành công!")
        return conn
    except mysql.connector.Error as err:
        print(f"❌ Lỗi kết nối MySQL: {err}")
        return None

engine = create_engine("mysql+pymysql://lequocdai:@localhost/movies_recommendation?charset=utf8mb4")


@app.route('/check_login')
def check_login():
    print("🔍 Kiểm tra session hiện tại:", dict(session))
    logged_in = "user_id" in session
    return jsonify({"logged_in": logged_in})

@app.route('/login', methods=['GET'])
def login_page():
    return render_template('login.html')

@app.route('/login', methods=['POST'])
def login_submit():
    try:
        data = request.json
        username = data.get("username", "").strip()
        password = data.get("password", "")

        # ⚠️ Kiểm tra dữ liệu đầu vào
        if not username or not password:
            return jsonify({"success": False, "message": "❗ Please enter complete information!"}), 400

        if len(username) <= 4:
            return jsonify({"success": False, "message": "❗ Tên người dùng phải dài hơn 4 ký tự!"}), 400

        if not re.match(r'^[a-zA-Z0-9][a-zA-Z0-9._]*$', username):
            return jsonify({"success": False, "message": "❗ Tên người dùng không hợp lệ!"}), 400

        # 🔌 Kết nối DB
        conn = get_db_connection()
        cursor = conn.cursor()

        # 🔍 Truy vấn thông tin người dùng (BINARY để phân biệt hoa thường)
        cursor.execute("SELECT userId, password, role , is_locked  FROM users WHERE BINARY username = %s", (username,))
        user = cursor.fetchone()
        cursor.close()
        conn.close()

        if user:
            user_id, hashed_password, role, is_locked = user

            if is_locked:
                return jsonify({"success": False, "message": "🚫 Your account has been locked!"}), 403

            # ✅ Kiểm tra mật khẩu
            if check_password_hash(hashed_password, password):
                session.clear()
                session["user_id"] = user_id
                session["username"] = username
                session["role"] = role

                # ✅ Chỉ ghi log nếu là admin
                if role == "admin":
                    log_activity(user_id, username, "Đăng nhập hệ thống")

                print("[LOGIN] Đăng nhập thành công - user_id:", user_id, "| role:", role)

                redirect_url = url_for('admin_dashboard') if role == 'admin' else url_for('index')
                return jsonify({
                    "success": True,
                    "message": "✅ Login Successfully!",
                    "redirect": redirect_url
                })

        # ❌ Sai tên hoặc mật khẩu
        return jsonify({"success": False, "message": "❌ Wrong username or password!"}), 401

    except Exception as e:
        print("❌ Lỗi khi xử lý login:", e)
        traceback.print_exc()
        return jsonify({"success": False, "message": "🚨 Server errors. Please try again."}), 500

@app.route('/signup')
def signup_page():
    return render_template('signup.html')

def add_notification_for_new_user(userId, username):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO notifications (userId, title, message)
        VALUES (%s, %s, %s)
    """, (
        userId,
        "🆕 Người dùng mới",
        f"Tài khoản <b>{username}</b> đã đăng ký vào hệ thống."
    ))
    conn.commit()
    cursor.close()
    conn.close()

@app.route('/register', methods=['POST'])
def register():
    data = request.json
    username = data.get("username", "").strip()
    password = data.get("password", "")
    confirm_password = data.get("confirm_password", "")
    email = data.get("email", "").strip()

    # Kiểm tra độ dài username
    if len(username) <= 4:
        return jsonify({"success": False, "message": "Username Password must be longer than 4 characters."})

    # Kiểm tra độ dài mật khẩu
    if len(password) <= 4:
        return jsonify({"success": False, "message": "Password must be longer than 4 characters."})

    # Kiểm tra định dạng username
    if not re.match(r'^[a-zA-Z0-9][a-zA-Z0-9._]*$', username):
        return jsonify({"success": False, "message": "Username không hợp lệ (chỉ cho phép chữ, số, dấu chấm, gạch dưới)."})

    # Kiểm tra trống
    if not username or not password or not confirm_password or not email:
        return jsonify({"success": False, "message": "Please enter complete information."})

    # Kiểm tra email hợp lệ
    if not re.match(r'^[\w\.-]+@[\w\.-]+\.\w+$', email):
        return jsonify({"success": False, "message": "Email không hợp lệ."})

    # Kiểm tra xác nhận mật khẩu
    if password != confirm_password:
        return jsonify({"success": False, "message": "Confirmation password doesn't match."})

    print(f"👉 Đăng ký username: '{username}', email: '{email}'")

    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        # Kiểm tra username trùng
        cursor.execute("SELECT userId FROM users WHERE username = %s", (username,))
        if cursor.fetchone():
            return jsonify({"success": False, "message": "Username đã tồn tại!"})

        # Kiểm tra email trùng
        cursor.execute("SELECT userId FROM users WHERE email = %s", (email,))
        if cursor.fetchone():
            return jsonify({"success": False, "message": "Email đã được sử dụng!"})

    except IntegrityError as e:
        print("❌ Lỗi CSDL:", e)
        return jsonify({"success": False, "message": "🚨 Lỗi hệ thống. Vui lòng thử lại!"})
    finally:
        cursor.close()
        conn.close()

    # ✅ Lưu tạm vào session, chưa ghi DB
    session["pending_registration"] = {
        "username": username,
        "password": generate_password_hash(password),
        "email": email
    }

    return jsonify({"success": True, "message": "✅ Valid information, please continue to payment!"})

@app.route('/loginHelp', methods=['GET', 'POST'])
def login_help():
    if request.method == 'POST':
        data = request.json
        username = data.get("username", "").strip()
        new_password = data.get("newPassword", "")

        if not username or not new_password:
            return jsonify({"success": False, "message": "Please enter complete information."})

        conn = get_db_connection()
        cursor = conn.cursor()

        # Kiểm tra tồn tại username (phân biệt hoa thường)
        cursor.execute("SELECT userId FROM users WHERE BINARY username = %s", (username,))
        user = cursor.fetchone()

        if user:
            hashed_password = generate_password_hash(new_password)
            cursor.execute("UPDATE users SET password = %s WHERE BINARY username = %s", (hashed_password, username))
            conn.commit()
            cursor.close()
            conn.close()
            return jsonify({
                "success": True,
                "message": "✅ Password has been updated!",
                "redirect": url_for('login_page')  # Chuyển về trang login GET
            })
        else:
            cursor.close()
            conn.close()
            return jsonify({
                "success": True,
                "message": "✅ Password has been updated!",
            })

    return render_template('loginHelp.html')

@app.route('/send_reset_code', methods=['POST'])
def send_reset_code():
    data = request.get_json()
    email = data.get("email")

    if not email:
        return jsonify({"success": False, "message": "Email không được bỏ trống."})

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
    user = cursor.fetchone()
    cursor.close()
    conn.close()

    if not user:
        return jsonify({"success": False, "message": "Email không tồn tại trong hệ thống."})

    # Sinh OTP ngẫu nhiên
    code = str(random.randint(100000, 999999))
    session['reset_code'] = code
    session['reset_email'] = email
    session['reset_code_time'] = int(time.time())

    try:
        # Gửi mail bằng Flask-Mail
        msg = Message(
            subject="Mã xác nhận đặt lại mật khẩu",
            recipients=[email]
        )
        msg.body = f"""
            Xin chào,
            
            Bạn vừa yêu cầu đặt lại mật khẩu cho tài khoản của mình.
            Mã OTP của bạn là: {code}
            
            OTP có hiệu lực trong 5 phút.
            Vui lòng không chia sẻ mã này cho bất kỳ ai.
            
            Trân trọng,
            Movie System
            """
        mail.send(msg)

        return jsonify({"success": True, "message": "✅ Mã xác nhận đã được gửi đến email."})

    except Exception as e:
        print("❌ Lỗi gửi email:", e)
        return jsonify({"success": False, "message": "Không thể gửi email. Vui lòng thử lại sau."})

@app.route('/verify_reset_code', methods=['POST'])
def verify_reset_code():
    data = request.json
    code = data.get("code")
    new_password = data.get("new_password")
    username = data.get("username")
    email = data.get("email")

    # Kiểm tra các trường
    if not all([code, new_password, username, email]):
        return jsonify({"success": False, "message": "Thiếu thông tin cần thiết."})

    # Kiểm tra mã và thời gian hết hạn từ session
    if code != session.get("reset_code") or email != session.get("reset_email"):
        return jsonify({"success": False, "message": "Mã xác nhận không hợp lệ hoặc email không khớp."})

    if int(time.time()) - session.get("reset_code_time", 0) > 300:
        return jsonify({"success": False, "message": "Mã xác nhận đã hết hạn."})

    # Đổi mật khẩu trong DB
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT userId FROM users WHERE BINARY username = %s AND email = %s", (username, email))
    user = cursor.fetchone()
    if not user:
        return jsonify({"success": False, "message": "Không tìm thấy người dùng phù hợp."})

    hashed = generate_password_hash(new_password)
    cursor.execute("UPDATE users SET password = %s WHERE BINARY username = %s", (hashed, username))
    conn.commit()
    cursor.close()
    conn.close()

    session.pop("reset_code", None)
    session.pop("reset_email", None)
    session.pop("reset_code_time", None)

    return jsonify({
        "success": True,
        "message": "✅ Mật khẩu đã được cập nhật.",
        "redirect": url_for('login_page')  # Trang đăng nhập
    })

@app.route('/logout', methods=['POST'])
def logout():
    user_id = session.get("user_id")
    username = session.get("username")
    role = session.get("role")

    # ✅ Ghi log nếu là admin
    if role == "admin" and user_id and username:
        log_activity(user_id, username, "Đăng xuất hệ thống")

    session.clear()
    return jsonify({
        "success": True,
        "message": "Đăng xuất thành công",
        "redirect": url_for('index')
    })

@app.route('/get_username')
def get_username():
    if "user_id" in session and "username" in session:
        return jsonify({"logged_in": True, "username": session["username"]})
    else:
        return jsonify({"logged_in": False})

@app.route('/get_user_info')
def get_user_info():
    if "user_id" not in session:
        return jsonify({"logged_in": False})

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT username, email, role, created_at FROM users WHERE userId = %s", (session["user_id"],))
    user = cursor.fetchone()
    cursor.close()
    conn.close()

    if user:
        return jsonify({"logged_in": True, **user})
    return jsonify({"logged_in": False})

@app.route('/update_user_info', methods=['POST'])
def update_user_info():
    if "user_id" not in session:
        return jsonify({"success": False, "message": "Bạn chưa đăng nhập!"}), 401

    data = request.get_json()
    new_username = data.get("username", "").strip()
    new_email = data.get("email", "").strip()

    if not new_username or not new_email:
        return jsonify({"success": False, "message": "Vui lòng nhập đầy đủ thông tin."})

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Kiểm tra username/email trùng với user khác
    cursor.execute("SELECT * FROM users WHERE username = %s AND userId != %s", (new_username, session["user_id"]))
    if cursor.fetchone():
        return jsonify({"success": False, "message": "Tên người dùng đã tồn tại!"})

    cursor.execute("SELECT * FROM users WHERE email = %s AND userId != %s", (new_email, session["user_id"]))
    if cursor.fetchone():
        return jsonify({"success": False, "message": "Email đã được sử dụng!"})

    # Cập nhật thông tin
    cursor.execute("UPDATE users SET username = %s, email = %s WHERE userId = %s",
                   (new_username, new_email, session["user_id"]))
    conn.commit()

    # Cập nhật session
    session["username"] = new_username

    cursor.close()
    conn.close()
    return jsonify({"success": True, "message": "✅ Đã cập nhật thông tin!"})

@app.route('/change_password', methods=['POST'])
def change_password():
    if "user_id" not in session:
        return jsonify({"success": False, "message": "Bạn chưa đăng nhập!"}), 401

    data = request.get_json()
    current = data.get("current_password", "")
    new = data.get("new_password", "")
    confirm = data.get("confirm_password", "")

    if not current or not new or not confirm:
        return jsonify({"success": False, "message": "Vui lòng nhập đầy đủ thông tin."})

    if new != confirm:
        return jsonify({"success": False, "message": "Mật khẩu xác nhận không khớp!"})

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT password FROM users WHERE userId = %s", (session["user_id"],))
    user = cursor.fetchone()

    if not user or not check_password_hash(user["password"], current):
        cursor.close()
        conn.close()
        return jsonify({"success": False, "message": "Mật khẩu hiện tại không đúng!"})

    new_hashed = generate_password_hash(new)
    cursor.execute("UPDATE users SET password = %s WHERE userId = %s", (new_hashed, session["user_id"]))
    conn.commit()

    cursor.close()
    conn.close()
    return jsonify({"success": True, "message": "✅ Đổi mật khẩu thành công!"})


@app.route('/delete_account', methods=['POST'])
def delete_account():
    user_id = session.get("user_id")

    if not user_id:
        return jsonify({"success": False, "message": "Bạn chưa đăng nhập!"})

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Phương pháp AN TOÀN: Xóa thủ công từng bảng theo đúng thứ tự

        # Danh sách các bảng cần xóa theo thứ tự (bảng con trước)
        delete_queries = [
            ("review_likes", """
                DELETE FROM review_likes 
                WHERE ratingId IN (SELECT ratingId FROM ratings WHERE userId = %s)
            """),
            ("ratings", "DELETE FROM ratings WHERE userId = %s"),
            ("favorites", "DELETE FROM favorites WHERE userId = %s"),
            ("watch_history", "DELETE FROM watch_history WHERE userId = %s"),
            ("watch_sessions", "DELETE FROM watch_sessions WHERE userId = %s"),
            ("notifications", "DELETE FROM notifications WHERE userId = %s"),
            ("payments", "DELETE FROM payments WHERE userId = %s"),  # <- QUAN TRỌNG
            ("activity_logs", "DELETE FROM activity_logs WHERE userId = %s"),  # <- QUAN TRỌNG
        ]

        deleted_counts = {}

        for table_name, query in delete_queries:
            try:
                cursor.execute(query, (user_id,))
                deleted_counts[table_name] = cursor.rowcount
                conn.commit()  # Commit sau mỗi lần xóa
                print(f"✅ Đã xóa {cursor.rowcount} bản ghi từ {table_name}")
            except Exception as table_error:
                print(f"⚠️ Lỗi khi xóa {table_name}: {table_error}")
                # Tiếp tục với bảng tiếp theo
                conn.rollback()

        # Cuối cùng: xóa user
        cursor.execute("DELETE FROM users WHERE userId = %s", (user_id,))
        conn.commit()

        # Xóa session
        session.clear()

        return jsonify({
            "success": True,
            "message": "✅ Tài khoản đã được xoá thành công!"
        })

    except Exception as e:
        print("❌ Lỗi khi xoá tài khoản:", e)

        # Phương án cuối cùng: dùng SET FOREIGN_KEY_CHECKS = 0
        try:
            conn2 = get_db_connection()
            cursor2 = conn2.cursor()

            cursor2.execute("SET FOREIGN_KEY_CHECKS = 0")
            cursor2.execute("DELETE FROM users WHERE userId = %s", (user_id,))
            cursor2.execute("SET FOREIGN_KEY_CHECKS = 1")

            conn2.commit()

            cursor2.close()
            conn2.close()

            # Xóa session
            session.clear()

            return jsonify({
                "success": True,
                "message": "✅ Tài khoản đã được xoá thành công (dùng phương pháp đặc biệt)!"
            })

        except Exception as e2:
            print("❌ Lỗi phương pháp đặc biệt:", e2)
            return jsonify({
                "success": False,
                "message": f"Không thể xóa tài khoản. Lỗi: {str(e)}"
            })

    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

def get_setting(key_name, fallback='on'):
    conn = get_db_connection()
    if not conn:
        return fallback

    try:
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM settings WHERE key_name = %s", (key_name,))
        row = cursor.fetchone()
        return row[0] if row else fallback
    except Exception as e:
        print(f"Lỗi khi đọc cài đặt '{key_name}': {e}")
        return fallback
    finally:
        conn.close()

def set_setting(key_name, new_value):
    conn = get_db_connection()
    if not conn:
        return False

    try:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO settings (key_name, value)
            VALUES (%s, %s)
            ON DUPLICATE KEY UPDATE value = %s
        """, (key_name, new_value, new_value))
        conn.commit()
        return True
    except Exception as e:
        print(f"Lỗi khi cập nhật cài đặt '{key_name}': {e}")
        return False
    finally:
        conn.close()

@app.route('/movie_details/<int:movie_id>', methods=['GET'])
def movie_details(movie_id):
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        if conn is None:
            return jsonify({"error": "Không thể kết nối database"}), 500

        query = """
            SELECT movieId, title, genres, overview, release_date, runtime,
                   vote_average, vote_count, poster_url, poster_update, tmdbId, video_url
            FROM movies
            WHERE movieId = %s
        """
        cursor = conn.cursor(dictionary=True)
        cursor.execute(query, (movie_id,))
        movie = cursor.fetchone()

        if not movie:
            return jsonify({"error": "Không tìm thấy phim!"}), 404

        # ✅ Xử lý poster URL
        poster_url = None
        if movie.get("poster_update") and str(movie["poster_update"]).startswith("http"):
            poster_url = movie["poster_update"]
        elif movie.get("poster_url") and str(movie["poster_url"]).startswith("http"):
            poster_url = movie["poster_url"]
        else:
            tmdb_info = fetch_tmdb_info(movie["title"])
            poster_url = tmdb_info.get("poster") or "https://via.placeholder.com/200x280?text=No+Image"

            # 🚀 Cập nhật poster mới vào DB nếu lấy được từ TMDb
            if poster_url and "placeholder" not in poster_url:
                update_cursor = conn.cursor()
                update_query = "UPDATE movies SET poster_update = %s WHERE movieId = %s"
                update_cursor.execute(update_query, (poster_url, movie_id))
                conn.commit()
                update_cursor.close()
                print(f"✅ Poster updated (mysql.connector) for '{movie['title']}' → {poster_url}")

        # similar_movies = get_similar_movies(movie_id, top_n=5)

        # ✅ Chuẩn hóa dữ liệu tránh lỗi None
        response_data = {
            "movieId": movie["movieId"],
            "title": movie["title"] or "Không rõ",
            "genres": movie["genres"] or "Không có thông tin",
            "description": movie["overview"] or "Không có mô tả",
            "release_date": str(movie["release_date"]) if movie["release_date"] else "Không rõ",
            "runtime": movie["runtime"] or 0,
            "vote_average": float(movie["vote_average"]) if movie["vote_average"] else 0.0,
            "vote_count": movie["vote_count"] or 0,
            "poster": poster_url,
            "video_url": movie.get("video_url") or "/static/movies/Minions_2015.mp4",
            # "similar_movies": similar_movies
        }

        return jsonify(response_data)

    except Exception as e:
        print(f"❌ Lỗi API movie_details: {e}")
        return jsonify({"error": f"Lỗi server! Chi tiết: {str(e)}"}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

@app.route("/api/increase_view_count", methods=["POST"])
def increase_view_count():
    movie_id = request.args.get("movie_id")
    if not movie_id:
        return jsonify({"success": False, "message": "Thiếu movie_id"}), 400

    try:
        with engine.begin() as conn:
            query = "UPDATE movies SET view_count = view_count + 1 WHERE movieId = :movie_id"
            conn.execute(text(query), {"movie_id": movie_id})

        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500

@app.route('/movie_trailer_by_title')
def movie_trailer_by_title():
    title = request.args.get("title", "").strip()
    if not title:
        return jsonify({"error": "Thiếu tên phim!"}), 400

    try:
        # Tìm kiếm phim để lấy TMDb ID
        search_url = f"https://api.themoviedb.org/3/search/movie?api_key={TMDB_API_KEY}&query={title}"
        search_res = requests.get(search_url).json()
        results = search_res.get("results", [])

        if not results:
            return jsonify({"error": "Không tìm thấy phim trên TMDb!"}), 404

        tmdb_id = results[0].get("id")

        # Lấy trailer của phim
        trailer_url = f"https://api.themoviedb.org/3/movie/{tmdb_id}/videos?api_key={TMDB_API_KEY}&language=en-US"
        trailer_res = requests.get(trailer_url).json()

        for video in trailer_res.get("results", []):
            if video["type"] == "Trailer" and video["site"] == "YouTube":
                return jsonify({"youtube_key": video["key"]})

        return jsonify({"error": "Không tìm thấy trailer"}), 404

    except Exception as e:
        print("❌ Lỗi khi lấy trailer:", e)
        return jsonify({"error": "Lỗi server!"}), 500

model = SentenceTransformer('paraphrase-MiniLM-L6-v2')
movie_texts = []
movie_vectors = None
movie_rows = []
corpus_emb = None
faiss_index = None

# Cache cho kết quả tìm kiếm (LRU cache)
search_cache = OrderedDict()
CACHE_SIZE = 1000  # Giữ 1000 kết quả tìm kiếm gần nhất


# ====== TẠO CACHE EMBEDDINGS LÚC KHỞI ĐỘNG ======
def build_movie_cache():
    global movie_vectors, movie_texts, movie_rows, corpus_emb, faiss_index
    print("🔄 Đang load dữ liệu phim từ DB...")

    conn = get_db_connection()
    if conn is None:
        print("❌ Không thể kết nối database")
        return

    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
                   SELECT movieId, title, overview, poster_url, poster_update, genres
                   FROM movies LIMIT 10000
                   """)
    movie_rows = cursor.fetchall()
    cursor.close()
    conn.close()

    # Gộp dữ liệu để mô hình hiểu nội dung phim
    movie_texts = [f"{r['title']} {r.get('overview', '')} {r.get('genres', '')}" for r in movie_rows]

    # Nếu đã có file cache → load luôn
    if os.path.exists("movie_vectors.npy"):
        print("⚡ Đang load embeddings từ file cache...")
        movie_vectors = np.load("movie_vectors.npy")
    else:
        print("🚀 Đang tạo embeddings lần đầu, vui lòng đợi...")
        movie_vectors = model.encode(movie_texts, convert_to_numpy=True, show_progress_bar=True, batch_size=128)
        np.save("movie_vectors.npy", movie_vectors)
        print("✅ Đã lưu cache embeddings vào movie_vectors.npy")

    # ✅ Tạo FAISS index cho tìm kiếm nhanh hơn
    print("🚀 Đang xây dựng FAISS index...")
    dimension = movie_vectors.shape[1]
    faiss_index = faiss.IndexFlatIP(dimension)  # Inner product = cosine similarity
    movie_vectors_normalized = movie_vectors / np.linalg.norm(movie_vectors, axis=1, keepdims=True)
    faiss_index.add(movie_vectors_normalized.astype('float32'))
    print(f"✅ Đã xây dựng FAISS index với {faiss_index.ntotal} vectors")

    # ✅ Tạo tensor sẵn để tăng tốc tìm kiếm (dự phòng)
    corpus_emb = torch.tensor(movie_vectors, dtype=torch.float32)
    print("✅ Hoàn tất khởi tạo cache!")


# Gọi thread nền để build cache khi server khởi động
threading.Thread(target=build_movie_cache, daemon=True).start()


# ====== HÀM PHỤ: XỬ LÝ THÊM KẾT QUẢ PHIM ======
def append_result(row, boost_score, results):
    """Thêm phim vào kết quả tìm kiếm"""
    movie_id = row.get("movieId") or row.get("id")
    title = row.get("title", "")
    overview = row.get("overview") or row.get("description") or ""
    genres = row.get("genres") or row.get("genre") or ""

    # Lấy poster từ các trường khác nhau
    current_poster = (
            row.get("poster_update") or
            row.get("poster_url") or
            row.get("poster_path") or
            row.get("poster")
    )

    # Đảm bảo có poster hợp lệ
    poster_url = ensure_poster(movie_id, title, current_poster)

    # Tạo result object với đầy đủ thông tin cho frontend
    result = {
        "id": str(movie_id),
        "movieId": str(movie_id),
        "title": title,
        "overview": overview[:200] + "..." if len(overview) > 200 else overview,
        "poster": poster_url,  # Dùng 'poster' thay vì 'poster_path'
        "poster_path": poster_url,  # Giữ cả hai để tương thích
        "poster_url": poster_url,
        "genres": genres,
        "similarity_score": f"{boost_score:.3f}",
        "vote_average": row.get("vote_average", 0),
        "release_date": row.get("release_date", ""),
        "backdrop_path": row.get("backdrop_path") or row.get("backdrop_url") or ""
    }

    results.append(result)
    return result


# ====== HÀM TÌM KIẾM SIÊU TỐC VỚI FAISS ======
@app.route('/search_movies', methods=['GET', 'POST'])
def search_movies_fast():
    global movie_vectors, movie_rows, corpus_emb, faiss_index, search_cache

    try:
        # Cho phép cả GET và POST
        query = request.form.get('query', '').strip() if request.method == 'POST' else request.args.get('query',
                                                                                                        '').strip()
        if not query:
            return jsonify({'error': 'Query cannot be empty.'}), 400

        # ✅ Kiểm tra cache trước
        cache_key = query.lower()
        if cache_key in search_cache:
            print(f"⚡ Cache hit cho query: {query}")
            return jsonify({"results": search_cache[cache_key]})

        # ✅ Kiểm tra dữ liệu đã nạp
        if movie_vectors is None or len(movie_rows) == 0 or faiss_index is None:
            return jsonify({'error': 'Dữ liệu phim chưa được nạp xong, vui lòng thử lại sau.'}), 503

        query_lower = query.lower()
        exact_matches, partial_matches = [], []

        # ==========================
        # 🔹 1️⃣ Lọc chính xác theo tiêu đề trước (TỐI ƯU HÓA)
        # ==========================
        for i, row in enumerate(movie_rows):
            title = row['title']
            title_lower = title.lower()
            if title_lower == query_lower:
                exact_matches.append(row)
            elif query_lower in title_lower:
                partial_matches.append(row)
            # Dừng sớm nếu đã tìm thấy đủ kết quả tốt
            if len(exact_matches) >= 5:
                break

        results = []

        # ✅ Ưu tiên các kết quả khớp chính xác trước
        for row in exact_matches:
            append_result(row, 1.2, results)
        for row in partial_matches:
            append_result(row, 1.1, results)

        # ==========================
        # 🔹 2️⃣ Dùng FAISS semantic search nếu kết quả còn ít
        # ==========================
        if len(results) < 10:
            # Encode query và chuẩn hóa
            query_emb = model.encode(query, convert_to_numpy=True)
            query_emb = query_emb / np.linalg.norm(query_emb)
            query_emb = query_emb.reshape(1, -1).astype('float32')

            # Tìm kiếm với FAISS (nhanh hơn nhiều)
            k = min(20, len(movie_rows))  # Số kết quả tối đa
            scores, indices = faiss_index.search(query_emb, k)

            added_ids = {r["movieId"] for r in results}
            for idx, score in zip(indices[0], scores[0]):
                if idx < len(movie_rows) and idx >= 0:  # Đảm bảo index hợp lệ
                    row = movie_rows[int(idx)]
                    if row["movieId"] in added_ids:
                        continue
                    # Chỉ thêm nếu score đủ cao hoặc còn ít kết quả
                    if score > 0.3 or len(results) < 5:
                        append_result(row, float(score), results)
                    if len(results) >= 15:  # Giới hạn kết quả
                        break

        # ==========================
        # 🔹 3️⃣ Sắp xếp lại theo độ ưu tiên
        # ==========================
        results.sort(key=lambda x: float(x["similarity_score"]), reverse=True)
        final_results = results[:10]

        # ✅ Lưu vào cache
        if len(search_cache) >= CACHE_SIZE:
            search_cache.popitem(last=False)
        search_cache[cache_key] = final_results

        return jsonify({"results": final_results})

    except Exception as e:
        logging.exception("🔥 Error in /search_movies_fast:")
        return jsonify({'error': f'Server error: {str(e)}'}), 500

@app.route('/autocomplete', methods=['GET'])
def autocomplete():
    query = request.args.get('q', '').strip().lower()
    if not query:
        return jsonify([])

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # 🔎 Tìm phim trong DB (ưu tiên title)
        cursor.execute("""
            SELECT DISTINCT title
            FROM movies
            WHERE LOWER(title) LIKE %s
            LIMIT 5
        """, (f"%{query}%",))
        rows = cursor.fetchall()

        suggestions = [row[0] for row in rows]

        cursor.close()
        conn.close()
        return jsonify(suggestions)

    except Exception as e:
        print(f"❌ Lỗi autocomplete: {e}")
        return jsonify([])

@app.route('/search_by_genre', methods=['POST'])
def search_by_genre():
    genre = request.form.get('genre', '').strip().lower()
    if not genre:
        return jsonify({'results': []})

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # ⚡ Truy vấn nhanh bằng INSTR thay vì LIKE
        query = """
            SELECT movieId, title, overview, poster_url, poster_update, genres
            FROM movies
            WHERE INSTR(LOWER(genres), %s) > 0
            ORDER BY popularity DESC
            LIMIT 10
        """
        cursor.execute(query, (genre,))
        rows = cursor.fetchall()

        if not rows:
            return jsonify({'results': [], 'message': 'Không tìm thấy phim phù hợp.'})

        results = []

        for row in rows:
            movie_id = row["movieId"]
            title = row["title"]
            overview = row.get("overview") or ""
            genres = row.get("genres") or ""

            # 🧩 Ưu tiên poster_update > poster_url
            current_poster = row.get("poster_update") or row.get("poster_url")

            # ✅ Dùng ensure_poster để đảm bảo ảnh hợp lệ và auto-update nền
            poster_url = ensure_poster(movie_id, title, current_poster)

            results.append({
                "movieId": movie_id,
                "title": title,
                "overview": overview,
                "poster_path": poster_url,
                "genres": genres
            })

        return jsonify({"results": results})

    except Exception as e:
        logging.exception("🔥 Lỗi trong /search_by_genre:")
        return jsonify({"error": f"Lỗi server: {str(e)}"}), 500

    finally:
        cursor.close()
        conn.close()

# # ---- HÀM PHỤ: CHUẨN HÓA POSTER ----
def _prepare_movie_results(movie_list):
    """
    Trả về danh sách phim có poster hợp lệ.
    - Ưu tiên poster_update > poster_url
    - Nếu thiếu poster, tự gọi TMDb qua ensure_poster()
    - Nếu lấy được poster mới -> cập nhật vào DB (poster_update)
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    results = []
    updated_posters = []

    for m in movie_list:
        movie_id = m.get("movieId")
        title = m.get("title") or ""
        overview = m.get("overview") or ""
        genres = m.get("genres") or ""
        runtime = m.get("runtime") or 0
        vote_average = m.get("vote_average") or 0.0
        popularity = m.get("popularity") or 0.0

        # ⚡ Ưu tiên poster_update > poster_url
        current_poster = m.get("poster_update") or m.get("poster_url") or m.get("poster")

        # ✅ Dùng ensure_poster() — đảm bảo ảnh hợp lệ hoặc fetch từ TMDb
        final_poster = ensure_poster(movie_id, title, current_poster)

        # 🧩 Nếu có poster mới khác với DB hiện tại -> cập nhật vào cột poster_update
        if final_poster and final_poster != (m.get("poster_update") or ""):
            updated_posters.append((final_poster, movie_id))

        results.append({
            "movieId": movie_id,
            "title": title,
            "overview": overview,
            "genres": genres,
            "runtime": runtime,
            "vote_average": vote_average,
            "popularity": popularity,
            "poster": final_poster,  # ✅ key thống nhất với frontend
        })

    # 🛠️ Cập nhật poster_update trong DB để lần sau cache có ảnh sẵn
    if updated_posters:
        try:
            cursor.executemany("UPDATE movies SET poster_update = %s WHERE movieId = %s", updated_posters)
            conn.commit()
            print(f"✅ Đã cập nhật {len(updated_posters)} poster mới trong DB.")
        except Exception as e:
            print(f"⚠️ Không thể cập nhật poster_update: {e}")

    cursor.close()
    conn.close()
    return results

# CẤU HÌNH / SIÊU THAM SỐ (Hyperparameters) - ĐÃ CẬP NHẬT
# -----------------------------
TFIDF_MAX_FEATURES = 5000
SVD_COMPONENTS = 50
COLLAB_WEIGHT = 0.4          # Giảm nhẹ collaborative (với người dùng mới)
CONTENT_WEIGHT = 0.5         # Tăng content-based (tốt cho người dùng mới)
POPULARITY_WEIGHT = 0.1      # Tăng nhẹ popularity fallback
TOP_CANDIDATES_MULT = 5
MIN_RATINGS_FOR_CF = 2       # Giảm ngưỡng để dùng CF sớm hơn
# -----------------------------
# 1️⃣ Lưu trữ cache dữ liệu phim trong bộ nhớ (để tránh truy vấn DB nhiều lần)
@lru_cache(maxsize=1)
def _cached_movies_data():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT movieId, title, genres, overview, vote_average, vote_count,
               runtime, popularity, poster_url, poster_update
        FROM movies
        WHERE vote_count > 5
    """)
    rows = cursor.fetchall()
    cursor.close()
    conn.close()
    return rows

def get_all_movies_data(force_reload=False):
    if force_reload:
        _cached_movies_data.cache_clear()
    return _cached_movies_data()

# 2️⃣ Xây dựng ma trận TF-IDF (cache lại để tăng tốc)
@lru_cache(maxsize=1)
def get_tfidf_matrix(force_reload=False):
    if force_reload:
        get_tfidf_matrix.cache_clear()
    movies = get_all_movies_data()
    corpus = [f"{m['title']} {m['genres']} {m['overview']}" for m in movies]
    vectorizer = TfidfVectorizer(stop_words='english', max_features=TFIDF_MAX_FEATURES)
    tfidf_matrix = vectorizer.fit_transform(corpus)  # sparse matrix (n_movies, n_features)
    return tfidf_matrix, vectorizer

# 3️⃣ Tạo ma trận đặc trưng ẩn (latent matrix) từ dữ liệu đánh giá (Collaborative)
@lru_cache(maxsize=1)
def get_item_latents(force_reload=False):
    """
    Build item latent vectors using user-item rating matrix and TruncatedSVD.
    Returns: item_latent_matrix (n_items, SVD_COMPONENTS), movie_id_list (list order)
    """
    if force_reload:
        get_item_latents.cache_clear()

    # 3.1 Lấy dữ liệu rating từ DB
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT userId, movieId, rating FROM ratings")
    rows = cursor.fetchall()
    cursor.close()
    conn.close()
    if not rows:
        # Nếu không có dữ liệu đánh giá thì trả ma trận rỗng
        movies = get_all_movies_data()
        n = len(movies)
        return np.zeros((n, SVD_COMPONENTS)), [m['movieId'] for m in movies]

    # Tạo mapping giữa movieId và chỉ số trong ma trận
    movies = get_all_movies_data()
    movie_id_list = [m['movieId'] for m in movies]
    movie_id_to_idx = {mid: i for i, mid in enumerate(movie_id_list)}
    user_ids = {}
    user_list = []

    # Danh sách hàng/cột/giá trị cho ma trận thưa
    rows_idx = []
    cols_idx = []
    data_vals = []

    # Chuyển rating thành ma trận thưa
    for r in rows:
        uid = str(r['userId'])
        mid = r['movieId']
        rating = r['rating']
        if mid not in movie_id_to_idx:
            continue
        if uid not in user_ids:
            user_ids[uid] = len(user_list)
            user_list.append(uid)
        uidx = user_ids[uid]
        midx = movie_id_to_idx[mid]
        rows_idx.append(uidx)
        cols_idx.append(midx)
        data_vals.append(float(rating))

    # Nếu không có giao nhau giữa ratings và movies
    if len(rows_idx) == 0:
        return np.zeros((len(movie_id_list), SVD_COMPONENTS)), movie_id_list

    # Xây dựng ma trận rating dạng CSR (thưa)
    user_count = len(user_list)
    item_count = len(movie_id_list)
    rating_matrix = csr_matrix((data_vals, (rows_idx, cols_idx)), shape=(user_count, item_count))

    # Thực hiện TruncatedSVD trên ma trận transpose để tạo vector latent cho phim
    try:
        svd = TruncatedSVD(n_components=min(SVD_COMPONENTS, min(rating_matrix.shape)-1 if min(rating_matrix.shape)>1 else 1), random_state=42)
        item_latent = svd.fit_transform(rating_matrix.T)
    except Exception as e:
        print("⚠️ Lỗi khi tạo item_latent:", e)
        # fallback zeros
        item_latent = np.zeros((item_count, SVD_COMPONENTS))

    return item_latent, movie_id_list

# 4️⃣ Tính xếp hạng độ phổ biến của phim
@lru_cache(maxsize=1)
def get_popularity_rank(force_reload=False):
    if force_reload:
        get_popularity_rank.cache_clear()
    movies = get_all_movies_data()
    # sort by vote_average, vote_count, popularity
    ranked = sorted(movies, key=lambda x: (x.get("vote_average",0), x.get("vote_count",0), x.get("popularity",0)), reverse=True)
    return [m['movieId'] for m in ranked]

def normalize(arr):
    """
    Chuẩn hóa mảng về khoảng [0, 1] bằng min-max scaling.
    """
    if arr is None or len(arr) == 0:
        return arr
    a = np.array(arr, dtype=float)
    if a.max() - a.min() <= 1e-9:
        return np.zeros_like(a)
    return (a - a.min()) / (a.max() - a.min())

def recommend_movies(user_id, top_n=10, force_reload=False):
    """
    Hybrid recommender - TEST MODE:
      - CHỈ cần có tiến trình xem video (watch_progress > 0) là hiện gợi ý
      - KHÔNG dùng click history
    """
    # Nếu có yêu cầu làm mới cache
    if force_reload:
        get_tfidf_matrix.cache_clear()
        get_item_latents.cache_clear()
        get_popularity_rank.cache_clear()
        _cached_movies_data.cache_clear()

    movies = get_all_movies_data()
    if not movies:
        return []

    tfidf_matrix, vectorizer = get_tfidf_matrix()
    item_latent, movie_id_list = get_item_latents()
    movie_id_to_idx = {m['movieId']: i for i, m in enumerate(movies)}

    # 🔥 Lấy thông tin đánh giá từ ratings VÀ watch history
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Lấy các phim người dùng đã đánh giá
    cursor.execute("SELECT movieId, rating FROM ratings WHERE userId = %s", (user_id,))
    user_ratings_rows = cursor.fetchall()

    # 🔥 TEST: CHỈ CẦN có tiến trình xem video (watch_progress > 0) là tính
    cursor.execute("""
                   SELECT movieId, inferred_rating, watch_progress
                   FROM watch_history
                   WHERE userId = %s
                     AND inferred_rating IS NOT NULL
                     AND watch_progress > 0
                   ORDER BY last_updated DESC LIMIT 10
                   """, (user_id,))
    watch_history_rows = cursor.fetchall()

    cursor.close()
    conn.close()

    # 🔥 Kết hợp ratings thực tế và inferred ratings từ watch history
    all_user_preferences = []

    # Thêm ratings thực tế
    for r in user_ratings_rows:
        all_user_preferences.append({
            "movieId": r["movieId"],
            "rating": float(r["rating"]),
            "type": "explicit",
            "weight": 1.0
        })
        print(f"📝 Sử dụng explicit rating: {r['movieId']} - rating: {r['rating']}")

    # 🔥 TEST: CHỈ CẦN 1 watch history có tiến trình xem > 0
    if len(watch_history_rows) > 0:
        print(f"✅ TEST MODE: Đã có {len(watch_history_rows)} phim có tiến trình xem > 0 - Sẽ tạo gợi ý")
        for w in watch_history_rows:
            inferred_rating = float(w["inferred_rating"]) if w["inferred_rating"] else 1.5
            watch_progress = float(w["watch_progress"]) if w["watch_progress"] else 0

            # Tính trọng số dựa trên watch_progress
            weight = max(0.3, min(watch_progress / 100, 0.8))  # 0.3-0.8
            all_user_preferences.append({
                "movieId": w["movieId"],
                "rating": inferred_rating,
                "type": "implicit",
                "weight": weight
            })
            print(f"🎬 Sử dụng watch history: {w['movieId']} - rating: {inferred_rating} - progress: {watch_progress}%")
    else:
        print(f"⚠️ Chưa có phim nào có tiến trình xem > 0")

    # 🔥 Nếu có preferences (rating thực tế HOẶC có watch history)
    if all_user_preferences:
        print(f"📊 TEST: Có {len(all_user_preferences)} preferences để tính toán gợi ý")

        rated_indices = []
        rated_values = []
        rating_weights = []

        for pref in all_user_preferences:
            mid = pref["movieId"]
            idx = movie_id_to_idx.get(mid)
            if idx is not None:
                rated_indices.append(idx)
                rated_values.append(pref["rating"])
                rating_weights.append(pref["weight"])

        if rated_indices:
            # ---------- Content-based part ----------
            try:
                user_tfidf_vectors = tfidf_matrix[rated_indices]
                r_arr = np.array(rated_values)
                w_arr = np.array(rating_weights)

                # Tính weighted average (có trọng số)
                rating_center = np.average(r_arr, weights=w_arr)
                weights = (r_arr - rating_center).reshape(-1, 1) * w_arr.reshape(-1, 1)

                if hasattr(user_tfidf_vectors, "toarray"):
                    user_dense = user_tfidf_vectors.toarray()
                else:
                    user_dense = np.asarray(user_tfidf_vectors)

                weighted = (user_dense * weights).sum(axis=0)
                if np.allclose(weighted, 0) and user_dense.size:
                    user_vec = np.average(user_dense, axis=0, weights=w_arr).reshape(1, -1)
                else:
                    user_vec = weighted.reshape(1, -1)

            except Exception as e:
                print("⚠️ Lỗi khi tạo user_vec (content):", e)
                user_vec = np.zeros((1, tfidf_matrix.shape[1]))

            # Tính content similarity
            try:
                content_sim = cosine_similarity(user_vec, tfidf_matrix).flatten()
            except Exception as e:
                dense_tfidf = tfidf_matrix.toarray() if hasattr(tfidf_matrix, "toarray") else np.asarray(tfidf_matrix)
                content_sim = cosine_similarity(user_vec, dense_tfidf).flatten()

            # ---------- Collaborative part ----------
            collab_sim = np.zeros_like(content_sim)
            try:
                if item_latent is not None and item_latent.shape[0] == len(movies):
                    rated_latents = item_latent[rated_indices]
                    r_arr = np.array(rated_values)
                    w_arr = np.array(rating_weights)

                    if rated_latents.size:
                        rating_center = np.average(r_arr, weights=w_arr)
                        weights = (r_arr - rating_center).reshape(-1, 1) * w_arr.reshape(-1, 1)
                        user_latent = (rated_latents * weights).sum(axis=0)

                        if np.allclose(user_latent, 0):
                            user_latent = np.average(rated_latents, axis=0, weights=w_arr)

                        user_latent = user_latent.reshape(1, -1)
                        collab_sim = cosine_similarity(user_latent, item_latent).flatten()
                    else:
                        collab_sim = np.zeros(len(movies))
                else:
                    collab_sim = np.zeros(len(movies))
            except Exception as e:
                print("⚠️ Lỗi khi tính collaborative similarity:", e)
                collab_sim = np.zeros(len(movies))

            # ---------- Popularity score ----------
            pop_scores = np.zeros(len(movies))
            try:
                vals = np.array([(m.get("vote_average", 0) * m.get("vote_count", 0)) for m in movies], dtype=float)
                if vals.max() > 0:
                    pop_scores = vals / (vals.max())
            except Exception:
                pop_scores = np.zeros(len(movies))

            # ---------- Combine scores ----------
            c_sim = normalize(content_sim)
            k_sim = normalize(collab_sim)
            p_sim = normalize(pop_scores)

            hybrid_scores = CONTENT_WEIGHT * c_sim + COLLAB_WEIGHT * k_sim + POPULARITY_WEIGHT * p_sim

            # Loại bỏ phim đã xem/đánh giá
            seen_movie_ids = set([pref["movieId"] for pref in all_user_preferences])
            for mid in seen_movie_ids:
                idx = movie_id_to_idx.get(mid)
                if idx is not None and 0 <= idx < hybrid_scores.shape[0]:
                    hybrid_scores[idx] = -1.0

            # Lấy danh sách ứng viên
            candidates_k = max(top_n * TOP_CANDIDATES_MULT, top_n)
            if hybrid_scores.size == 0:
                return []

            top_candidate_indices = np.argpartition(hybrid_scores, -candidates_k)[-candidates_k:]
            top_candidate_indices = top_candidate_indices[np.argsort(hybrid_scores[top_candidate_indices])][::-1]
            top_indices = top_candidate_indices[:top_n]

            top_movies = [movies[int(i)] for i in top_indices]
            return _prepare_movie_results(top_movies)

    # 🔥 TEST: Luôn trả về phim phổ biến nếu không có dữ liệu
    print("📊 TEST: Fallback - Trả về phim phổ biến")
    pop_ids = get_popularity_rank()
    top = []
    for mid in pop_ids:
        if len(top) >= top_n:
            break
        idx = movie_id_to_idx.get(mid)
        if idx is not None:
            top.append(movies[idx])
    return _prepare_movie_results(top)

@app.route('/api/quick_recommend')
def quick_recommend():
    """API gợi ý nhanh - TEST MODE: chỉ cần có watch history (tiến trình xem > 0)"""
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({"success": False, "message": "Not logged in"})

    # 🔥 TEST MODE: CHỈ CẦN có watch history với watch_progress > 0
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # 1. Đếm số rating
    cursor.execute("SELECT COUNT(*) as count FROM ratings WHERE userId = %s", (user_id,))
    rating_count = cursor.fetchone()['count']

    # 2. Đếm số watch history (chỉ cần watch_progress > 0)
    cursor.execute("""
        SELECT COUNT(*) as count FROM watch_history 
        WHERE userId = %s 
        AND inferred_rating IS NOT NULL
        AND watch_progress > 0
    """, (user_id,))
    watch_count = cursor.fetchone()['count']

    cursor.close()
    conn.close()

    # 🔥 TEST MODE: CHỈ CẦN 1 trong 2 (ưu tiên rating trước)
    has_enough_data = False
    condition_met = None

    if rating_count >= 1:
        has_enough_data = True
        condition_met = f"Đã có {rating_count} rating"
    elif watch_count >= 1:  # 🔥 CHỈ CẦN 1 watch history có tiến trình xem > 0
        has_enough_data = True
        condition_met = f"Đã có {watch_count} phim có tiến trình xem"

    print(f"📊 User {user_id} - Ratings: {rating_count}, Watches: {watch_count} - Condition met: {condition_met}")

    if has_enough_data:
        # ✅ User đã thỏa điều kiện, hiện gợi ý
        movies = recommend_movies(user_id, top_n=10, force_reload=True)

        has_movies = bool(movies and len(movies) > 0)

        return jsonify({
            "success": True,
            "movies": movies if movies else [],
            "show_recommendations": has_movies,
            "condition_met": condition_met,
            "counts": {
                "ratings": rating_count,
                "watches": watch_count
            }
        })
    else:
        # ❌ User chưa thỏa điều kiện nào
        return jsonify({
            "success": True,
            "movies": [],
            "show_recommendations": False,
            "message": "Hãy xem ít nhất 1 phim để nhận gợi ý!",
            "counts": {
                "ratings": rating_count,
                "watches": watch_count
            }
        })


@app.route('/api/check_and_show_recommendations', methods=['POST'])
def check_and_show_recommendations():
    """API kiểm tra và trả về gợi ý ngay nếu đạt điều kiện"""
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({"success": False, "message": "Not logged in"})

    try:
        data = request.json
        if not data:
            return jsonify({"success": False, "message": "No data provided"})

        action_type = data.get('action', 'check')  # 'rating', 'watch', 'check'
    except Exception as e:
        print(f"❌ Lỗi parse JSON: {e}")
        return jsonify({"success": False, "message": "Invalid JSON data"})

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Đếm số rating
    cursor.execute("SELECT COUNT(*) as count FROM ratings WHERE userId = %s", (user_id,))
    rating_count = cursor.fetchone()['count']

    # Đếm số watch history (chỉ cần watch_progress > 0)
    cursor.execute("""
        SELECT COUNT(*) as count FROM watch_history 
        WHERE userId = %s 
        AND inferred_rating IS NOT NULL
        AND watch_progress > 0
    """, (user_id,))
    watch_count = cursor.fetchone()['count']

    cursor.close()
    conn.close()

    print(f"📊 API check_and_show: User {user_id} - Ratings: {rating_count}, Watches: {watch_count}")

    # KIỂM TRA ĐIỀU KIỆN: CHỈ CẦN 1 TRONG 2
    has_enough_data = False
    condition_met = None

    if rating_count >= 1:
        has_enough_data = True
        condition_met = f"Đã có {rating_count} rating"
    elif watch_count >= 1:  # CHỈ CẦN 1 phim có tiến trình xem
        has_enough_data = True
        condition_met = f"Đã xem {watch_count} phim"

    if has_enough_data:
        movies = recommend_movies(user_id, top_n=10, force_reload=True)
        has_movies = bool(movies and len(movies) > 0)

        print(f"✅ Đủ điều kiện: {condition_met}, có {len(movies) if movies else 0} phim gợi ý")

        return jsonify({
            "success": True,
            "movies": movies if movies else [],
            "show_recommendations": has_movies,
            "condition_met": condition_met,
            "counts": {
                "ratings": rating_count,
                "watches": watch_count
            }
        })
    else:
        print(f"❌ Chưa đủ điều kiện: rating={rating_count}, watch={watch_count}")
        return jsonify({
            "success": True,
            "show_recommendations": False,
            "counts": {
                "ratings": rating_count,
                "watches": watch_count
            },
            "message": f"Chưa đủ điều kiện: đánh giá 1 phim (hiện có: {rating_count}) hoặc xem 1 phim (hiện có: {watch_count})"
        })


@app.route('/api/user/preferences')
def get_user_preferences():
    """API để debug và kiểm tra preferences của người dùng"""
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({"error": "Not logged in"}), 401

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Lấy ratings thực tế
    cursor.execute("SELECT movieId, rating FROM ratings WHERE userId = %s", (user_id,))
    explicit_ratings = cursor.fetchall()

    # Lấy watch history
    cursor.execute("""
                   SELECT movieId, inferred_rating, watch_progress
                   FROM watch_history
                   WHERE userId = %s
                     AND inferred_rating IS NOT NULL
                   ORDER BY last_updated DESC
                   """, (user_id,))
    implicit_ratings = cursor.fetchall()

    cursor.close()
    conn.close()

    return jsonify({
        "user_id": user_id,
        "explicit_ratings_count": len(explicit_ratings),
        "implicit_ratings_count": len(implicit_ratings),
        "explicit_ratings": explicit_ratings,
        "implicit_ratings": implicit_ratings
    })

@app.route('/recommend', methods=['GET'])
def recommend():
    # 🔒 Kiểm tra đăng nhập
    if "user_id" not in session:
        return jsonify({"success": False, "message": "Chưa đăng nhập!"})

    # ⚙️ Kiểm tra trạng thái gợi ý (on/off)
    if get_setting("recommendation_status") == 'off':
        return jsonify({"success": False, "message": "Hệ thống gợi ý đang bị tắt."})

    user_id = session["user_id"]

    try:
        # 🔍 Kiểm tra user đã có đánh giá chưa
        conn = get_db_connection()
        cursor = conn.cursor(buffered=True)
        cursor.execute("SELECT COUNT(*) FROM ratings WHERE userId = %s", (user_id,))
        rated_count = cursor.fetchone()[0]
        cursor.close()
        conn.close()

        # ⚠️ Nếu chưa có đánh giá thì không gợi ý
        if rated_count == 0:
            return jsonify({
                "success": False,
                "message": "Bạn chưa có đánh giá nào, hãy đánh giá phim để nhận gợi ý!"
            })

        # ✅ Nếu đã có đánh giá, tiến hành gợi ý
        recommended_movies = recommend_movies(user_id)

        if not recommended_movies:
            return jsonify({
                "success": False,
                "message": "Không có dữ liệu gợi ý!"
            })

        # 🧠 Trả về danh sách phim gợi ý
        return jsonify({
            "success": True,
            "movies": recommended_movies
        })

    except Exception as e:
        print(f"❌ Lỗi recommend: {e}")
        return jsonify({
            "success": False,
            "message": f"Lỗi server: {str(e)}"
        })

def get_movie_from_db(movie_id: int = None, title: str = None):
    """
    Trả về DataFrame chứa hàng phim.
    Luôn dùng parameterized query để tránh lỗi quote / SQL injection.
    """
    if movie_id is None and not title:
        return pd.DataFrame()

    try:
        if movie_id is not None:
            # Chỉ ép int nếu movie_id thực sự là số
            movie_id_int = int(movie_id)
            sql = text("""
                SELECT movieId, title, genres, overview, release_date, runtime,
                       vote_average, vote_count, poster_url, poster_update, video_url
                FROM movies
                WHERE movieId = :movie_id
                LIMIT 1
            """)
            return pd.read_sql(sql, engine, params={"movie_id": movie_id_int})

        if title:
            # search by exact title
            sql = text("""
                SELECT movieId, title, genres, overview, release_date, runtime,
                       vote_average, vote_count, poster_url, poster_update, video_url
                FROM movies
                WHERE title = :title
                LIMIT 1
            """)
            return pd.read_sql(sql, engine, params={"title": title})

    except Exception as e:
        print("Lỗi DB trong get_movie_from_db:", e)
        return pd.DataFrame()

def get_movie_details(movie_id: int = None, title: str = None):
    try:
        df = get_movie_from_db(movie_id=movie_id, title=title)
        if df.empty:
            tm = fetch_tmdb_info(title or "")
            return {
                "movieId": movie_id,
                "title": title or "Unknown",
                "genres": tm.get("genres", ""),
                "description": tm.get("overview", ""),
                "poster": tm.get("poster") or "https://via.placeholder.com/200x280?text=No+Image",
                "synced": False  # 🚀 đánh dấu chưa đồng bộ
            }

        m = df.iloc[0]
        poster_url = m.get("poster_update")
        if not poster_url or "No+Image" in str(poster_url):
            poster_url = m.get("poster_url")

        # Nếu chưa có poster thật → gọi TMDb API để bổ sung và cập nhật ngay
        if not poster_url or "No+Image" in str(poster_url):
            tmdb_info = fetch_tmdb_info(m["title"])
            poster_url = tmdb_info.get("poster", "https://via.placeholder.com/200x280?text=No+Image")

            if poster_url and "No+Image" not in poster_url:
                with engine.begin() as conn:
                    conn.execute(
                        text("UPDATE movies SET poster_url = :poster WHERE movieId = :mid"),
                        {"poster": poster_url, "mid": m["movieId"]}
                    )
                synced = True
            else:
                synced = False
        else:
            synced = True

        return {
            "movieId": int(m["movieId"]),
            "title": m["title"],
            "genres": m["genres"] or "",
            "description": m["overview"] or "",
            "poster": poster_url,
            "synced": synced  # ✅ thông báo frontend rằng poster đã hợp lệ
        }

    except Exception as e:
        print("❌ Lỗi get_movie_details:", e)
        return {
            "movieId": movie_id,
            "title": title or "Unknown",
            "genres": "",
            "description": "",
            "poster": "https://via.placeholder.com/200x280?text=No+Image",
            "synced": False
        }

def get_movies_by_ids(ids: list):
    from sqlalchemy import text
    if not ids:
        return pd.DataFrame(columns=["movieId","title","genres","poster","overview"])

    placeholders = ", ".join([f":id{i}" for i in range(len(ids))])
    sql = text(f"""
        SELECT movieId, title, genres, poster_url, poster_update, overview
        FROM movies
        WHERE movieId IN ({placeholders})
    """)
    params = {f"id{i}": int(ids[i]) for i in range(len(ids))}
    df = pd.read_sql(sql, engine, params=params)

    # Xử lý fallback poster
    posters = []
    for _, row in df.iterrows():
        poster = row["poster_update"] or row["poster_url"]
        if not poster:  # nếu DB không có poster thì fallback TMDb
            tmdb_info = fetch_tmdb_info(row["title"])
            poster = tmdb_info.get("poster", "https://via.placeholder.com/200x280?text=No+Image")
        posters.append(poster)

    df["poster"] = posters
    return df[["movieId", "title", "genres", "poster", "overview"]]

def fetch_tmdb_poster(title):
    """Gọi TMDB API để lấy poster_path mới nhất."""
    try:
        url = f"{TMDB_BASE_URL}/search/movie"
        params = {"api_key": TMDB_API_KEY, "query": title, "language": "en-US"}
        r = requests.get(url, params=params, timeout=5)
        data = r.json()
        if data.get("results"):
            path = data["results"][0].get("poster_path")
            if path:
                return f"https://image.tmdb.org/t/p/w500{path}"
    except Exception as e:
        print("⚠️ Lỗi fetch_tmdb_poster:", e)
    return PLACEHOLDER

@lru_cache(maxsize=1000)
def fetch_tmdb_info(title):
    """Lấy thông tin phim từ TMDb (có cache)"""
    if not title or not TMDB_API_KEY:
        return {}

    try:
        # Search movie
        search_url = f"{TMDB_BASE_URL}/search/movie"
        params = {
            "api_key": TMDB_API_KEY,
            "query": title,
            "language": "en-US",
            "page": 1
        }

        response = requests.get(search_url, params=params, timeout=3)
        if response.status_code != 200:
            return {}

        data = response.json()
        if not data.get("results"):
            return {}

        # Lấy kết quả đầu tiên
        movie = data["results"][0]
        movie_id = movie.get("id")

        # Lấy poster
        poster = None
        if movie.get("poster_path"):
            poster = f"https://image.tmdb.org/t/p/w500{movie['poster_path']}"

        # Lấy chi tiết (nếu có movie_id)
        genres = ""
        overview = ""

        if movie_id:
            try:
                detail_url = f"{TMDB_BASE_URL}/movie/{movie_id}"
                detail_params = {
                    "api_key": TMDB_API_KEY,
                    "language": "en-US"
                }
                detail_resp = requests.get(detail_url, params=detail_params, timeout=3)
                if detail_resp.status_code == 200:
                    detail_data = detail_resp.json()
                    genres_list = [g["name"] for g in detail_data.get("genres", [])]
                    genres = ", ".join(genres_list) if genres_list else ""
                    overview = detail_data.get("overview", "")[:300]  # Giới hạn độ dài
            except:
                pass  # Bỏ qua nếu lỗi detail

        return {
            "poster": poster,
            "genres": genres,
            "overview": overview
        }

    except Exception as e:
        print(f"⚠️ Lỗi fetch_tmdb_info: {e}")
        return {}

def is_valid_url(url):
    """Kiểm tra nhanh xem link có hiển thị được không (HEAD -> GET fallback)."""
    if not url or not url.startswith("http"):
        return False
    try:
        resp = requests.head(url, timeout=2)
        if resp.status_code == 200:
            return True
        # Một số CDN chặn HEAD → fallback GET
        resp = requests.get(url, stream=True, timeout=2)
        return resp.status_code == 200
    except requests.RequestException:
        return False

def update_poster_in_db(movie_id, new_poster_url):
    """Cập nhật poster vào database - FIXED"""
    try:
        conn = get_db_connection()
        if conn:
            cursor = conn.cursor()

            # Kiểm tra xem cột poster_update có tồn tại không
            cursor.execute("SHOW COLUMNS FROM movies LIKE 'poster_update'")
            column_exists = cursor.fetchone()

            if column_exists:
                query = """
                    UPDATE movies 
                    SET poster_update = %s 
                    WHERE movieId = %s
                """
            else:
                query = """
                    UPDATE movies 
                    SET poster_url = %s 
                    WHERE movieId = %s
                """

            cursor.execute(query, (new_poster_url, movie_id))
            conn.commit()  # FIX: Dùng commit() của mysql.connector
            cursor.close()
            conn.close()

            print(f"✅ Updated poster for movie {movie_id}")
            return True
        return False
    except Exception as e:
        print(f"⚠️ Lỗi update_poster_in_db (movieId={movie_id}): {e}")
        return False

def ensure_poster(movie_id, title, current_poster):
    """
    Đảm bảo có poster hợp lệ
    Trả về poster ngay lập tức, cập nhật sau trong background
    """
    # 1. Kiểm tra cache
    cache_key = f"{movie_id}_{title}"
    if cache_key in poster_cache:
        cached = poster_cache[cache_key]
        if is_valid_url(cached):
            return cached

    # 2. Kiểm tra current_poster
    if current_poster and is_valid_url(current_poster):
        poster_cache[cache_key] = current_poster
        return current_poster

    # 3. Lấy từ TMDb trong background thread
    def fetch_and_update():
        try:
            tmdb_info = fetch_tmdb_info(title)
            new_poster = tmdb_info.get("poster")

            if new_poster and is_valid_url(new_poster):
                # Cập nhật cache
                poster_cache[cache_key] = new_poster

                # Cập nhật database (không block)
                update_poster_in_db(movie_id, new_poster)

                print(f"✅ Fetched poster for '{title}'")
            else:
                # Dùng placeholder nếu không tìm thấy
                poster_cache[cache_key] = PLACEHOLDER
        except Exception as e:
            print(f"⚠️ Error fetching poster for '{title}': {e}")

    # Chạy trong thread riêng
    threading.Thread(target=fetch_and_update, daemon=True).start()

    # 4. Trả về placeholder tạm thời
    return PLACEHOLDER


def log_activity(userId, username, action):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO activity_logs (userId, action) VALUES (%s, %s)", (userId, f"{username} - {action}"))
    conn.commit()
    cursor.close()
    conn.close()

@app.route('/admin')
def admin_dashboard():
    print("✅ Đã vào trang admin")

    if session.get("role") != "admin":
        return redirect(url_for('index'))  # Chặn nếu không phải admin

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT userId, username, email, role FROM users")
    users = cursor.fetchall()

    cursor.execute("SELECT * FROM activity_logs ORDER BY timestamp DESC LIMIT 20")
    logs = cursor.fetchall()

    # Tổng số người dùng
    cursor.execute("SELECT COUNT(*) AS total_users FROM users")
    total_users = cursor.fetchone()["total_users"]

    # Tổng số phim
    cursor.execute("SELECT COUNT(*) AS total_movies FROM movies")
    total_movies = cursor.fetchone()["total_movies"]

    # Tổng số đánh giá
    cursor.execute("SELECT COUNT(*) AS total_ratings FROM ratings")
    total_ratings = cursor.fetchone()["total_ratings"]

    # Tổng số yêu thích (chỉ từ bảng favorites)
    cursor.execute("SELECT COUNT(*) AS total_favorites FROM favorites")
    total_favorites = cursor.fetchone()["total_favorites"]

    # Thông báo gần đây
    cursor.execute("""
            SELECT n.title, n.message, n.created_at
            FROM notifications n
            ORDER BY n.created_at DESC
            LIMIT 10
        """)
    notifications = cursor.fetchall()

    cursor.execute("""
            SELECT title, view_count
            FROM movies
            ORDER BY view_count DESC
            LIMIT 5
        """)
    top_viewed_movies = cursor.fetchall()

    for n in notifications:
        if isinstance(n["created_at"], datetime):
            n["created_at"] = n["created_at"].strftime("%Y-%m-%d %H:%M:%S")

    cursor.close()
    conn.close()

    return render_template("admin.html",
                           users=users, activity_logs=logs,
                           notifications=notifications,
                           total_users=total_users,
                           total_movies=total_movies,
                           total_ratings=total_ratings,
                           total_favorites=total_favorites,
                           top_viewed_movies=top_viewed_movies)

@app.route('/admin/users')
def manage_users():
    if session.get("role") != "admin":
        return redirect(url_for('index'))

    search_query = request.args.get("search", "").strip()
    page = int(request.args.get("page", 1))  # Trang hiện tại
    per_page = 25                            # Số user/trang
    offset = (page - 1) * per_page

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        if search_query:
            count_query = "SELECT COUNT(*) FROM users WHERE username LIKE %s"
            cursor.execute(count_query, (f"%{search_query}%",))
            total_users = cursor.fetchone()['COUNT(*)']

            query = """
                SELECT userId, username, email, role , is_locked 
                FROM users 
                WHERE username LIKE %s 
                LIMIT %s OFFSET %s
            """
            cursor.execute(query, (f"%{search_query}%", per_page, offset))
        else:
            cursor.execute("SELECT COUNT(*) FROM users")
            total_users = cursor.fetchone()['COUNT(*)']

            query = "SELECT userId, username, email, role , is_locked  FROM users LIMIT %s OFFSET %s"
            cursor.execute(query, (per_page, offset))

        users = cursor.fetchall()
        total_pages = (total_users + per_page - 1) // per_page

    finally:
        cursor.close()
        conn.close()

    return render_template(
        "admin_users.html",
        users=users,
        search_query=search_query,
        current_page=page,
        total_pages=total_pages
    )

def remove_accents(input_str):
    nfkd_form = unicodedata.normalize('NFD', input_str)
    return ''.join([c for c in nfkd_form if not unicodedata.combining(c)])

@app.route("/admin_search_users")
def admin_search_users():
    search_query = request.args.get("search", "").strip()
    page = request.args.get("page", 1, type=int)
    per_page = 10

    conn = get_db_connection()
    if not conn:
        return "Không thể kết nối CSDL", 500
    cursor = conn.cursor(dictionary=True)

    if search_query:
        keyword_no_accents = remove_accents(search_query).lower()
        cursor.execute("SELECT * FROM users")
        all_users = cursor.fetchall()

        filtered_users = [
            u for u in all_users
            if keyword_no_accents in remove_accents(u["username"]).lower()
        ]

        total_users = len(filtered_users)
        total_pages = (total_users + per_page - 1) // per_page

        start = (page - 1) * per_page
        users = filtered_users[start:start + per_page]

        cursor.close()
        conn.close()

        return render_template(
            "admin_users.html",
            users=users,
            search_query=search_query,
            current_page=page,
            total_pages=total_pages,
            no_results=(total_users == 0)
        )

    else:
        offset = (page - 1) * per_page
        cursor.execute("SELECT * FROM users LIMIT %s OFFSET %s", (per_page, offset))
        users = cursor.fetchall()

        cursor.execute("SELECT COUNT(*) AS total FROM users")
        total_users = cursor.fetchone()["total"]
        total_pages = (total_users + per_page - 1) // per_page

        cursor.close()
        conn.close()

        return render_template(
            "admin_users.html",
            users=users,
            search_query="",
            current_page=page,
            total_pages=total_pages,
            no_results=(total_users == 0)
        )

@app.route('/admin/delete_user', methods=['POST'])
def delete_user():
    if session.get("role") != "admin":
        return jsonify({"success": False, "message": "Không có quyền!"}), 403

    data = request.get_json()
    user_id = data.get("user_id")

    if not user_id:
        return jsonify({"success": False, "message": "Thiếu user_id!"}), 400

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Lấy thông tin user
        cursor.execute("SELECT username, role FROM users WHERE userId = %s", (user_id,))
        user_to_delete = cursor.fetchone()

        if not user_to_delete:
            return jsonify({"success": False, "message": "Người dùng không tồn tại!"}), 404

        # Kiểm tra không cho xóa admin hoặc chính mình
        current_user_id = session.get("user_id")
        if int(user_id) == current_user_id:
            return jsonify({
                "success": False,
                "message": "❌ Bạn không thể xóa chính tài khoản của mình ở đây! Hãy dùng chức năng 'Xóa tài khoản' trong profile."
            }), 403

        if user_to_delete["role"] == "admin":
            return jsonify({
                "success": False,
                "message": "❌ Không thể xóa tài khoản admin khác! Chỉ có thể xóa user thường."
            }), 403

        # BẮT ĐẦU TRANSACTION
        conn.begin()

        # XÓA TẤT CẢ DỮ LIỆU LIÊN QUAN (giống như trên)
        # 1. Xóa review_likes
        cursor.execute("""
            DELETE rl FROM review_likes rl
            JOIN ratings r ON rl.ratingId = r.ratingId
            WHERE r.userId = %s
        """, (user_id,))

        # 2. Xóa ratings
        cursor.execute("DELETE FROM ratings WHERE userId = %s", (user_id,))

        # 3. Xóa favorites
        cursor.execute("DELETE FROM favorites WHERE userId = %s", (user_id,))

        # 4. Xóa watch_history
        cursor.execute("DELETE FROM watch_history WHERE userId = %s", (user_id,))

        # 5. Xóa watch_sessions
        cursor.execute("DELETE FROM watch_sessions WHERE userId = %s", (user_id,))

        # 6. Xóa notifications
        cursor.execute("DELETE FROM notifications WHERE userId = %s", (user_id,))

        # 7. Xóa payments
        cursor.execute("DELETE FROM payments WHERE userId = %s", (user_id,))

        # 8. Xóa activity_logs
        cursor.execute("DELETE FROM activity_logs WHERE userId = %s", (user_id,))

        # 9. CUỐI CÙNG: Xóa user
        cursor.execute("DELETE FROM users WHERE userId = %s", (user_id,))

        # COMMIT TRANSACTION
        conn.commit()

        # Ghi log hoạt động cho admin (sau khi đã commit)
        log_activity(current_user_id, session.get("username"),
                     f"Đã xoá người dùng: {user_to_delete['username']} (ID: {user_id})")

        return jsonify({
            "success": True,
            "message": f"✅ Đã xóa user {user_to_delete['username']} thành công!"
        })

    except Exception as e:
        # ROLLBACK nếu có lỗi
        if conn:
            conn.rollback()

        print("❌ Lỗi khi xoá user:", e)

        # Thử phương pháp dự phòng: SET FOREIGN_KEY_CHECKS = 0
        try:
            conn2 = get_db_connection()
            cursor2 = conn2.cursor()

            # Tạm thời tắt kiểm tra foreign key
            cursor2.execute("SET FOREIGN_KEY_CHECKS = 0")

            # Xóa user và tất cả dữ liệu (có thể vi phạm constraint)
            cursor2.execute("DELETE FROM users WHERE userId = %s", (user_id,))

            # Bật lại kiểm tra foreign key
            cursor2.execute("SET FOREIGN_KEY_CHECKS = 1")

            conn2.commit()

            # Ghi log
            log_activity(current_user_id, session.get("username"),
                         f"Đã xoá người dùng (dùng FOREIGN_KEY_CHECKS=0): {user_to_delete.get('username', 'Unknown')} (ID: {user_id})")

            cursor2.close()
            conn2.close()

            return jsonify({
                "success": True,
                "message": f"✅ Đã xóa user thành công (sử dụng phương pháp đặc biệt)."
            })

        except Exception as e2:
            print("❌ Lỗi phương pháp dự phòng:", e2)
            return jsonify({
                "success": False,
                "message": f"Lỗi server: {str(e)}"
            }), 500

    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

@app.route("/admin/rename_user", methods=["POST"])
def rename_user():
    if session.get("role") != "admin":
        return jsonify({"success": False, "message": "Không có quyền"}), 403

    try:
        data = request.get_json()
        user_id = data.get("user_id")
        new_username = data.get("new_username", "").strip()

        if not new_username or len(new_username) <= 4:
            return jsonify({"success": False, "message": "Tên người dùng phải dài hơn 4 ký tự!"})

        # Kiểm tra tên mới có tồn tại chưa
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE BINARY username = %s", (new_username,))
        existing_user = cursor.fetchone()

        if existing_user:
            return jsonify({"success": False, "message": "Tên người dùng đã tồn tại!"})

        # Cập nhật tên người dùng
        cursor.execute("UPDATE users SET username = %s WHERE userId = %s", (new_username, user_id))
        conn.commit()

        log_activity(
            session["user_id"],  # người đang thao tác
            session["username"],  # tên của người thao tác
            f"Đổi tên người dùng có userId {user_id} thành '{new_username}'"
        )

        # ✅ Cập nhật session nếu là chính người đó
        if session.get("user_id") == int(user_id):
            session["username"] = new_username

        cursor.close()
        conn.close()

        return jsonify({"success": True, "message": "✅ Đổi tên thành công!"})

    except Exception as e:
        print("❌ Lỗi đổi tên:", e)
        traceback.print_exc()
        return jsonify({"success": False, "message": "Lỗi server"}), 500

@app.route("/admin/update_email", methods=["POST"])
def update_user_email():
    if session.get("role") != "admin":
        return jsonify({"success": False, "message": "Không có quyền"}), 403

    try:
        data = request.get_json()
        user_id = data.get("user_id")
        new_email = data.get("new_email", "").strip()

        # Kiểm tra email hợp lệ
        if not new_email or not re.match(r'^[\w\.-]+@[\w\.-]+\.\w+$', new_email):
            return jsonify({"success": False, "message": "Email không hợp lệ!"})

        # Kiểm tra email đã tồn tại
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE email = %s", (new_email,))
        existing_email = cursor.fetchone()
        if existing_email:
            return jsonify({"success": False, "message": "Email đã được sử dụng!"})

        # Cập nhật email
        cursor.execute("UPDATE users SET email = %s WHERE userId = %s", (new_email, user_id))
        conn.commit()

        # 📝 Ghi log hoạt động
        log_activity(
            session["user_id"],
            session["username"],
            f"Đổi email người dùng có userId {user_id} thành '{new_email}'"
        )

        cursor.close()
        conn.close()

        return jsonify({"success": True, "message": "✅ Đổi email thành công!"})
    except Exception as e:
        print("❌ Lỗi đổi email:", e)
        return jsonify({"success": False, "message": "Lỗi server"}), 500

@app.route("/admin/update_role", methods=["POST"])
def update_role():
    data = request.get_json()
    user_id = data.get("user_id")
    new_role = data.get("new_role")

    if new_role not in ["user", "admin"]:
        return jsonify({"success": False, "message": "❌ Role không hợp lệ!"})

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET role = %s WHERE userId = %s", (new_role, user_id))
        conn.commit()

        # 📝 Ghi log hoạt động
        log_activity(
            session["user_id"],
            session["username"],
            f"Đổi role người dùng có userId {user_id} thành '{new_role}'"
        )
        cursor.close()
        conn.close()
        return jsonify({"success": True, "message": "✅ Cập nhật quyền thành công!"})
    except Exception as e:
        print("❌ Lỗi cập nhật role:", e)
        return jsonify({"success": False, "message": "❌ Lỗi khi cập nhật role!"})

@app.route("/admin/toggle_lock", methods=["POST"])
def toggle_lock():
    if session.get("role") != "admin":
        return jsonify({"success": False, "message": "Không có quyền."})

    data = request.get_json()
    user_id = data.get("user_id")
    lock = data.get("lock")

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET is_locked = %s WHERE userId = %s", (lock, user_id))
        conn.commit()

        # Ghi lại hoạt động vào bảng logs
        action_text = "Khoá tài khoản" if lock else "Mở khoá tài khoản"

        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT username FROM users WHERE userId = %s", (user_id,))
        user_info = cursor.fetchone()
        username_target = user_info["username"] if user_info else f"userId {user_id}"

        log_activity(session["user_id"], session["username"],
                     f"{action_text} của người dùng: {username_target} (ID: {user_id})")

        cursor.close()
        conn.close()

        return jsonify({"success": True})
    except Exception as e:
        print("❌ Lỗi khi khoá/mở user:", e)
        return jsonify({"success": False, "message": "Lỗi server!"})

@app.route("/admin/bulk_action_users", methods=["POST"])
def bulk_action_users():
    """Xóa hoặc Khóa/Mở nhiều user"""
    if session.get("role") != "admin":
        return jsonify({"success": False, "message": "Không có quyền."})

    data = request.get_json()
    user_ids = data.get("user_ids", [])
    action = data.get("action")  # "delete" hoặc "lock" hoặc "unlock"

    if not user_ids:
        return jsonify({"success": False, "message": "Không có user nào được chọn!"})

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        if action == "delete":
            cursor.execute("DELETE FROM users WHERE userId IN (%s)" %
                           ",".join(["%s"] * len(user_ids)), tuple(user_ids))
            conn.commit()

            # Log
            for uid in user_ids:
                log_activity(session["user_id"], session["username"],
                             f"Xóa người dùng ID: {uid}")

        elif action in ["lock", "unlock"]:
            lock = 1 if action == "lock" else 0
            cursor.execute("UPDATE users SET is_locked = %s WHERE userId IN (%s)" %
                           (lock, ",".join(["%s"] * len(user_ids))), tuple(user_ids))
            conn.commit()

            # Log
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT userId, username FROM users WHERE userId IN (%s)" %
                           ",".join(["%s"] * len(user_ids)), tuple(user_ids))
            users = cursor.fetchall()

            action_text = "Khoá tài khoản" if lock else "Mở khoá tài khoản"
            for u in users:
                log_activity(session["user_id"], session["username"],
                             f"{action_text} của {u['username']} (ID: {u['userId']})")

        cursor.close()
        conn.close()
        return jsonify({"success": True})

    except Exception as e:
        print("❌ Lỗi bulk_action_users:", e)
        return jsonify({"success": False, "message": "Lỗi server!"})


@app.route('/admin/movies')
def admin_movies():
    if session.get("role") != "admin":
        return redirect(url_for("index"))

    search_query = request.args.get("search", "").strip()

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    if search_query:
        cursor.execute("""
            SELECT movieId, title, genres, overview, release_date, runtime,
                   production_companies, production_countries, poster, poster_update, video_url
            FROM movies
            WHERE title LIKE %s
            ORDER BY movieId DESC
            LIMIT 10
        """, (f"%{search_query}%",))
    else:
        cursor.execute("""
            SELECT movieId, title, genres, overview, release_date, runtime,
                   production_companies, production_countries, poster, poster_update, video_url
            FROM movies
            ORDER BY movieId DESC
            LIMIT 10
        """)

    movies = cursor.fetchall()
    cursor.close()
    conn.close()

    for movie in movies:
        if isinstance(movie["release_date"], date):
            movie["release_date"] = movie["release_date"].strftime("%Y-%m-%d")

    return render_template("admin_movies.html", movies=movies, search=search_query, no_results=(len(movies) == 0))

@app.route('/admin/add_movie', methods=['POST'])
def add_movie():
    if session.get("role") != "admin":
        return jsonify({"success": False, "message": "Không có quyền!"})

    # Lấy dữ liệu từ form
    title = request.form.get("title")
    genres = request.form.get("genres")
    overview = request.form.get("overview")
    release_date = request.form.get("release_date")
    runtime = request.form.get("runtime")
    production_companies = request.form.get("production_companies")
    production_countries = request.form.get("production_countries")

    poster_file = request.files.get("poster_file")
    video_file = request.files.get("video_file")

    poster_url = None
    video_url = None

    # ✅ Xử lý upload poster
    if poster_file and allowed_file(poster_file.filename, ALLOWED_IMAGE_EXTENSIONS):
        filename = secure_filename(poster_file.filename)
        filepath = os.path.join(app.config['POSTER_FOLDER'], filename)
        poster_file.save(filepath)
        poster_url = f"/static/posters/{filename}"

    # ✅ Xử lý upload video
    if video_file and allowed_file(video_file.filename, ALLOWED_VIDEO_EXTENSIONS):
        filename = secure_filename(video_file.filename)
        filepath = os.path.join(app.config['VIDEO_FOLDER'], filename)
        video_file.save(filepath)
        video_url = f"/static/movies/{filename}"

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO movies (
                title, genres, overview, release_date, runtime,
                production_companies, production_countries, poster_url, video_url
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            title, genres, overview, release_date, runtime,
            production_companies, production_countries, poster_url, video_url
        ))
        conn.commit()
        cursor.close()
        conn.close()

        log_activity(session["user_id"], session["username"], f"Đã thêm phim mới: {title}")
        return jsonify({"success": True})
    except Exception as e:
        print("❌ Lỗi khi thêm phim:", e)
        return jsonify({"success": False, "message": "Lỗi server!"})

@app.route('/admin/delete_movie', methods=['POST'])
def delete_movie():
    if session.get("role") != "admin":
        return jsonify({"success": False, "message": "Không có quyền!"}), 403

    data = request.get_json()
    movie_id = data.get("movie_id")

    if not movie_id:
        return jsonify({"success": False, "message": "Thiếu movie_id!"}), 400

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # 🔍 Lấy thông tin phim
        cursor.execute("SELECT title FROM movies WHERE movieId = %s", (movie_id,))
        movie = cursor.fetchone()

        if not movie:
            return jsonify({"success": False, "message": "Phim không tồn tại!"}), 404

        # 📝 Ghi log
        log_activity(session["user_id"], session["username"],
                     f"Đã xoá phim: {movie['title']} (ID: {movie_id})")

        # ❌ Thực hiện xoá
        cursor.execute("DELETE FROM movies WHERE movieId = %s", (movie_id,))
        conn.commit()

        return jsonify({"success": True})

    except Exception as e:
        print("❌ Lỗi khi xoá phim:", e)
        return jsonify({"success": False, "message": "Lỗi server!"}), 500
    finally:
        cursor.close()
        conn.close()

@app.route('/admin/bulk_delete_movies', methods=['POST'])
def bulk_delete_movies():
    if session.get("role") != "admin":
        return jsonify({"success": False, "message": "Không có quyền!"}), 403

    data = request.get_json()
    movie_ids = data.get("movie_ids", [])

    if not movie_ids or not isinstance(movie_ids, list):
        return jsonify({"success": False, "message": "Danh sách movie_ids không hợp lệ!"}), 400

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # 🔍 Lấy danh sách phim để log
        format_ids = ",".join(["%s"] * len(movie_ids))
        cursor.execute(f"SELECT movieId, title FROM movies WHERE movieId IN ({format_ids})", tuple(movie_ids))
        movies_to_delete = cursor.fetchall()

        # ❌ Xoá phim
        cursor.execute(f"DELETE FROM movies WHERE movieId IN ({format_ids})", tuple(movie_ids))
        conn.commit()

        # 📝 Ghi log
        for movie in movies_to_delete:
            log_activity(session["user_id"], session["username"],
                         f"Đã xoá phim: {movie['title']} (ID: {movie['movieId']})")

        return jsonify({"success": True, "deleted": len(movies_to_delete)})

    except Exception as e:
        print("❌ Lỗi khi xoá nhiều phim:", e)
        return jsonify({"success": False, "message": "Lỗi server!"}), 500
    finally:
        cursor.close()
        conn.close()

@app.route("/admin/rename_movie", methods=["POST"])
def rename_movie():
    try:
        data = request.get_json()
        movie_id = data.get("movieId")
        new_title = data.get("newTitle", "").strip()
        new_poster = data.get("newPoster", "").strip()

        if not movie_id or not new_title:
            return jsonify({"success": False, "message": "Thiếu thông tin!"})

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("UPDATE movies SET title=%s, poster=%s WHERE movieId=%s", (new_title, new_poster, movie_id))
        conn.commit()
        cursor.close()
        conn.close()

        return jsonify({"success": True})
    except Exception as e:
        print("❌ Lỗi khi đổi tên poster:", e)
        return jsonify({"success": False, "message": "Lỗi server!"})

@app.route('/admin/update_poster', methods=['POST'])
def update_poster():
    data = request.json
    movie_id = data.get("movieId")
    poster = data.get("poster", "").strip()

    if not movie_id or not poster:
        return jsonify({"success": False, "message": "Thiếu thông tin!"})

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE movies SET poster_update = %s WHERE movieId = %s
        """, (poster, movie_id))  # ✅ cập nhật poster_update
        conn.commit()
        cursor.close()
        conn.close()

        return jsonify({"success": True})
    except Exception as e:
        print("❌ Lỗi khi cập nhật poster:", e)
        return jsonify({"success": False, "message": "Lỗi server!"})

@app.route('/admin/get_movies', methods=['GET'])
def get_movies():
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT 
                movieId, title, genres, poster, poster_update,
                overview, release_date, runtime,
                production_companies, production_countries, video_url
            FROM movies
            LIMIT 20
        """)
        movies = cursor.fetchall()
        cursor.close()
        conn.close()

        # Ưu tiên poster_update nếu có
        for m in movies:
            m["poster"] = m.get("poster_update") or m.get("poster")

        return jsonify(movies)
    except Exception as e:
        print("❌ Lỗi lấy danh sách phim:", e)
        return jsonify([])

@app.route('/admin/update_movie', methods=['POST'])
def update_movie():
    movie_id = request.form.get("movieId")

    title = request.form.get("title", "").strip()
    genres = request.form.get("genres", "").strip()
    overview = request.form.get("overview", "").strip()
    release_date = request.form.get("release_date", "").strip()
    runtime = request.form.get("runtime", "").strip()
    companies = request.form.get("production_companies", "").strip()
    countries = request.form.get("production_countries", "").strip()

    # Poster file
    poster_file = request.files.get("poster_file")
    poster_url = None
    if poster_file and allowed_file(poster_file.filename, ALLOWED_IMAGE_EXTENSIONS):
        filename = secure_filename(poster_file.filename)
        filepath = os.path.join(app.config['POSTER_FOLDER'], filename)
        poster_file.save(filepath)
        poster_url = f"/static/posters/{filename}"

    video_file = request.files.get("video_file")
    video_url = None
    if video_file and allowed_file(video_file.filename, ALLOWED_VIDEO_EXTENSIONS):
        filename = secure_filename(video_file.filename)
        filepath = os.path.join(app.config['VIDEO_FOLDER'], filename)
        video_file.save(filepath)
        video_url = f"/static/movies/{filename}"

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE movies
            SET 
                title = %s,
                genres = %s,
                poster_update = COALESCE(%s, poster_update),
                overview = %s,
                release_date = %s,
                runtime = %s,
                production_companies = %s,
                production_countries = %s,
                video_url = COALESCE(%s, video_url)
            WHERE movieId = %s
        """, (
            title,
            genres,
            poster_url,   # nếu null thì giữ poster_update cũ
            overview,
            release_date,
            runtime,
            companies,
            countries,
            video_url,    # nếu null thì giữ video cũ
            movie_id
        ))
        conn.commit()
        cursor.close()
        conn.close()

        log_activity(session["user_id"], session["username"], f"Đã cập nhật phim '{title}' (ID: {movie_id})")

        return jsonify({"success": True})
    except Exception as e:
        print("❌ Lỗi khi cập nhật movie:", e)
        return jsonify({"success": False, "message": "Lỗi server!"})

@app.route('/admin/reviews')
def admin_reviews():
    if session.get("role") != "admin":
        return redirect(url_for("index"))

    user_search = request.args.get("user_search", "").strip()

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    if user_search:
        cursor.execute("""
            SELECT r.ratingId, r.rating, r.comment, r.timestamp, r.hidden,
                   m.title AS movie_title, u.username AS user_name
            FROM ratings r
            JOIN movies m ON r.movieId = m.movieId
            JOIN users u ON r.userId = u.userId
            WHERE u.username LIKE %s
            ORDER BY r.timestamp DESC
            LIMIT 15
        """, (f"%{user_search}%",))
    else:
        cursor.execute("""
            SELECT r.ratingId, r.rating, r.comment, r.timestamp, r.hidden,
                   m.title AS movie_title, u.username AS user_name
            FROM ratings r
            JOIN movies m ON r.movieId = m.movieId
            JOIN users u ON r.userId = u.userId
            ORDER BY r.timestamp DESC
            LIMIT 15
        """)

    reviews = cursor.fetchall()
    cursor.close()
    conn.close()

    return render_template("admin_reviews.html", reviews=reviews, user_search=user_search, no_results=(len(reviews) == 0))


@app.route('/add_review', methods=['POST'])
def add_review():
    data = request.json
    movie_id = data.get("movieId")
    rating = data.get("rating")
    comment = data.get("comment")
    user_id = session.get("user_id")  # Giả sử người dùng đã đăng nhập

    if not user_id:
        return jsonify({"success": False, "message": "Chưa đăng nhập!"})

    if not movie_id or not rating or comment is None:
        return jsonify({"success": False, "message": "Thiếu thông tin!"})

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Kiểm tra xem user đã từng đánh giá phim này chưa
        cursor.execute("SELECT * FROM ratings WHERE movieId = %s AND userId = %s", (movie_id, user_id))
        existing = cursor.fetchone()

        if existing:
            # Nếu đã có, cập nhật
            cursor.execute("""
                UPDATE ratings
                SET rating = %s, comment = %s, timestamp = CURRENT_TIMESTAMP
                WHERE movieId = %s AND userId = %s
            """, (rating, comment, movie_id, user_id))
        else:
            # Nếu chưa, thêm mới
            cursor.execute("""
                INSERT INTO ratings (movieId, userId, rating, comment)
                VALUES (%s, %s, %s, %s)
            """, (movie_id, user_id, rating, comment))

        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({"success": True})

    except Exception as e:
        print("❌ Lỗi khi thêm review:", e)
        return jsonify({"success": False, "message": "Lỗi server!"}), 500

@app.route("/admin/toggle_review_visibility", methods=["POST"])
def toggle_review_visibility():
    if session.get("role") != "admin":
        return jsonify({"success": False, "message": "Không có quyền!"}), 403

    data = request.get_json()
    rating_ids = data.get("rating_ids", [])
    action = data.get("action")  # "hide" hoặc "show"

    if not rating_ids or action not in ["hide", "show"]:
        return jsonify({"success": False, "message": "Dữ liệu không hợp lệ!"}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        new_hidden = 1 if action == "hide" else 0
        cursor.executemany(
            "UPDATE ratings SET hidden = %s WHERE ratingId = %s",
            [(new_hidden, rid) for rid in rating_ids]
        )
        conn.commit()

        log_activity(
            session["user_id"], session["username"],
            f"{'Ẩn' if action=='hide' else 'Hiện'} {len(rating_ids)} đánh giá"
        )

        cursor.close()
        conn.close()
        return jsonify({"success": True})
    except Exception as e:
        print("❌ Lỗi khi toggle review:", e)
        return jsonify({"success": False, "message": "Lỗi server!"}), 500

@app.route('/admin/favorites')
def admin_favorites():
    if session.get("role") != "admin":
        return redirect(url_for("index"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Lấy danh sách favorites từ bảng `favorites` (movieId)
    cursor.execute("""
        SELECT f.userId, f.movieId, f.added_at,
               u.username AS user_name,
               m.title AS movie_title
        FROM favorites f
        JOIN users u ON f.userId = u.userId
        JOIN movies m ON f.movieId = m.movieId
        ORDER BY f.added_at DESC
        LIMIT 15
    """)
    favorites = cursor.fetchall()

    # Top phim yêu thích nhất (movieId)
    cursor.execute("""
        SELECT m.title, COUNT(*) as total_favorites
        FROM favorites f
        JOIN movies m ON f.movieId = m.movieId
        GROUP BY f.movieId
        ORDER BY total_favorites DESC
        LIMIT 10
    """)
    top_movies = cursor.fetchall()

    # Thống kê yêu thích theo tháng
    cursor.execute("""
        SELECT DATE_FORMAT(added_at, '%%Y-%%m') AS month, COUNT(*) AS count
        FROM favorites
        GROUP BY month
        ORDER BY month ASC
    """)
    monthly_stats = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "admin_favorites.html",
        favorites=favorites,
        top_movies=top_movies,
        monthly_stats=monthly_stats
    )

@app.route('/admin/statistics')
def admin_statistics():
    if session.get("role") != "admin":
        return redirect(url_for("index"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Tổng số người dùng
    cursor.execute("SELECT COUNT(*) AS total_users FROM users")
    total_users = cursor.fetchone()["total_users"]

    # Tổng số phim
    cursor.execute("SELECT COUNT(*) AS total_movies FROM movies")
    total_movies = cursor.fetchone()["total_movies"]

    # Tổng số đánh giá
    cursor.execute("SELECT COUNT(*) AS total_ratings FROM ratings")
    total_ratings = cursor.fetchone()["total_ratings"]

    # Tổng số yêu thích (gộp cả 2 bảng)
    cursor.execute("SELECT (SELECT COUNT(*) FROM favorites) + (SELECT COUNT(*) FROM favorite_tmdb) AS total_favorites")
    total_favorites = cursor.fetchone()["total_favorites"]

    cursor.execute("""
        SELECT m.title, COUNT(r.ratingId) AS rating_count, ROUND(AVG(r.rating), 2) AS avg_rating
        FROM ratings r
        JOIN movies m ON r.movieId = m.movieId
        GROUP BY r.movieId
        ORDER BY rating_count DESC
        LIMIT 5
    """)
    top_movies = cursor.fetchall()

    cursor.execute("""
        SELECT u.username, COUNT(r.ratingId) AS review_count
        FROM ratings r
        JOIN users u ON r.userId = u.userId
        GROUP BY r.userId
        ORDER BY review_count DESC
        LIMIT 5
    """)
    top_users = cursor.fetchall()

    cursor.execute("""
        SELECT title, view_count
        FROM movies
        ORDER BY view_count DESC
        LIMIT 5
    """)
    top_viewed_movies = cursor.fetchall()

    cursor.execute("""
        SELECT DATE_FORMAT(added_at, '%%Y-%%m') AS month, COUNT(*) AS count
        FROM (
            SELECT added_at FROM favorites
            UNION ALL
            SELECT added_at FROM favorite_tmdb
        ) AS all_favorites
        GROUP BY month
        ORDER BY month
    """)
    monthly_stats = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template("admin_statistics.html",
                           total_users=total_users,
                           total_movies=total_movies,
                           total_ratings=total_ratings,
                           total_favorites=total_favorites,
                           top_movies=top_movies,
                           top_users=top_users,
                           top_viewed_movies=top_viewed_movies,
                           monthly_stats=monthly_stats)

@app.route("/api/recommendation-status", methods=["GET", "POST"])
def recommendation_status():
    if request.method == "GET":
        status = get_setting("recommendation_status")
        return jsonify({"status": status})

    elif request.method == "POST":
        data = request.get_json()
        new_status = data.get("status", "off")
        success = set_setting("recommendation_status", new_status)
        return jsonify({"success": success})


@app.route("/admin/recommendation-settings", methods=["GET", "POST"])
def recommendation_settings():
    if request.method == "POST":
        new_status = "on" if request.form.get("recommendation_status") == "on" else "off"
        success = set_setting("recommendation_status", new_status)
        if success:
            print(f"✅ Đã cập nhật recommendation status thành: {new_status}")
        else:
            print("❌ Lỗi khi cập nhật trạng thái gợi ý.")
        return redirect(url_for("admin.recommendation_settings"))

    current_status = get_setting("recommendation_status")
    return render_template("recommendation_settings.html", current_status=current_status)

@app.route("/admin/packages")
def admin_packages():
    if session.get("role") != "admin":
        return redirect(url_for("index"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # DEBUG 1: Kiểm tra dữ liệu trong bảng users
    print("\n=== DEBUG USERS TABLE ===")
    cursor.execute("SELECT userId, username, package_id FROM users WHERE package_id IS NOT NULL")
    users_with_packages = cursor.fetchall()
    print(f"Tổng số users có package: {len(users_with_packages)}")
    for user in users_with_packages:
        print(f"User: {user['username']}, Package ID: {user['package_id']}")

    # DEBUG 2: Kiểm tra dữ liệu trong bảng packages
    print("\n=== DEBUG PACKAGES TABLE ===")
    cursor.execute("SELECT package_id, name FROM packages")
    all_packages = cursor.fetchall()
    print(f"Tổng số packages: {len(all_packages)}")
    for pkg in all_packages:
        print(f"Package ID: {pkg['package_id']}, Name: {pkg['name']}")

    # Lấy tất cả gói
    cursor.execute("SELECT * FROM packages ORDER BY package_id ASC")
    packages = cursor.fetchall()

    print(f"\n=== DEBUG: Packages fetched from DB ===")
    print(f"Số lượng packages: {len(packages)}")

    # Đếm số người dùng cho từng gói một cách chi tiết
    for pkg in packages:
        cursor.execute("SELECT COUNT(*) as user_count FROM users WHERE package_id = %s", (pkg['package_id'],))
        result = cursor.fetchone()
        user_count = result['user_count'] if result else 0

        # DEBUG chi tiết từng gói
        cursor.execute("SELECT username FROM users WHERE package_id = %s", (pkg['package_id'],))
        users = cursor.fetchall()
        usernames = [u['username'] for u in users] if users else []

        print(f"\nPackage {pkg['package_id']} - '{pkg['name']}':")
        print(f"  User count từ query: {user_count}")
        print(f"  Users thực tế: {usernames}")

        # Gán giá trị trực tiếp
        pkg['active_users_count'] = user_count
        pkg['_debug_users'] = usernames  # Debug field

    cursor.close()
    conn.close()

    print("\n=== DEBUG: Final packages data ===")
    for pkg in packages:
        print(f"Package {pkg['package_id']}: active_users_count = {pkg.get('active_users_count', 'NOT SET')}")

    return render_template("admin_packages.html", packages=packages)
@app.route("/admin/api/check_package_status/<int:id>")
def check_package_status(id):
    if session.get("role") != "admin":
        return jsonify({"error": "Unauthorized"}), 403

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Lấy thông tin gói và số lượng người dùng
    cursor.execute("""
        SELECT p.*, 
               COUNT(u.userId) as user_count,
               GROUP_CONCAT(u.username) as usernames
        FROM packages p
        LEFT JOIN users u ON p.package_id = u.package_id
        WHERE p.package_id = %s
        GROUP BY p.package_id
    """, (id,))

    result = cursor.fetchone()

    # Lấy số giao dịch
    cursor.execute("SELECT COUNT(*) as payment_count FROM payments WHERE package_id = %s", (id,))
    payment_result = cursor.fetchone()

    cursor.close()
    conn.close()

    if not result:
        return jsonify({"error": "Package not found"}), 404

    return jsonify({
        "package_id": id,
        "package_name": result['name'],
        "status": result['status'],
        "available_for_new_users": bool(result['available_for_new_users']),
        "user_count": result['user_count'] or 0,
        "payment_count": payment_result['payment_count'] or 0,
        "usernames": result['usernames'].split(',') if result['usernames'] else []
    })
@app.route("/admin/api/get_replacement_packages")
def get_replacement_packages():
    if session.get("role") != "admin":
        return jsonify([]), 403

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT package_id, name, price, resolution, quality, 
               devices_supported, screens, duration_days
        FROM packages 
        WHERE status = 'active' 
          AND available_for_new_users = TRUE
        ORDER BY price ASC
    """)

    packages = cursor.fetchall()
    cursor.close()
    conn.close()

    return jsonify(packages)


# Route này dùng khi người dùng chưa đăng nhập xem các gói
@app.route("/package")
def view_packages():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT * FROM packages 
        WHERE status = 'active' 
          AND available_for_new_users = TRUE
        ORDER BY price ASC
    """)

    packages = cursor.fetchall()
    cursor.close()
    conn.close()

    return render_template("package.html", packages=packages)


# Route này dùng khi người dùng đã đăng nhập xem nâng cấp gói
@app.route("/upgrade")
def upgrade_package():
    if not session.get("user_id"):
        return redirect(url_for("login"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Lấy gói hiện tại của user
    cursor.execute("SELECT package_id FROM users WHERE userId = %s", (session.get("user_id"),))
    current_package = cursor.fetchone()

    # Lấy danh sách gói có thể nâng cấp lên (giá cao hơn hoặc khác gói hiện tại)
    if current_package:
        cursor.execute("""
            SELECT * FROM packages 
            WHERE status = 'active' 
              AND available_for_new_users = TRUE
              AND package_id != %s
            ORDER BY price ASC
        """, (current_package['package_id'],))
    else:
        cursor.execute("""
            SELECT * FROM packages 
            WHERE status = 'active' 
              AND available_for_new_users = TRUE
            ORDER BY price ASC
        """)

    packages = cursor.fetchall()
    cursor.close()
    conn.close()

    return render_template("upgrade.html", packages=packages, current_package=current_package)


@app.route("/admin/api/reactivate_package/<int:id>", methods=["POST"])
def reactivate_package(id):
    if session.get("role") != "admin":
        return jsonify({"success": False, "message": "Không có quyền!"})

    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        cursor.execute("""
            UPDATE packages 
            SET status = 'active', 
                available_for_new_users = TRUE,
                name = REPLACE(name, ' (DISCONTINUED)', '')
            WHERE package_id = %s
        """, (id,))

        conn.commit()

        cursor.execute("SELECT name FROM packages WHERE package_id = %s", (id,))
        package_name = cursor.fetchone()[0]

        log_activity(
            session.get("user_id"),
            session.get("username"),
            f"Đã kích hoạt lại gói '{package_name}' (ID: {id})"
        )

        return jsonify({
            "success": True,
            "message": f"✅ Đã kích hoạt lại gói '{package_name}'."
        })

    except Exception as e:
        conn.rollback()
        return jsonify({"success": False, "message": f"Lỗi: {str(e)}"})
    finally:
        cursor.close()
        conn.close()

@app.route("/admin/api/add_package", methods=["POST"])
def add_package():
    if session.get("role") != "admin":
        return jsonify({"success": False, "message": "Không có quyền truy cập!"})

    data = request.form
    name = data.get("name")
    price = data.get("price")
    resolution = data.get("resolution")
    quality = data.get("quality")
    devices_supported = data.get("devices_supported")
    screens = data.get("screens")
    downloads = data.get("downloads")
    duration_days = data.get("duration_days")

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO packages (name, price, resolution, quality, devices_supported, screens, downloads, duration_days)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
    """, (name, price, resolution, quality, devices_supported, screens, downloads, duration_days))
    conn.commit()
    conn.close()

    return jsonify({"success": True})


@app.route("/admin/api/edit_package/<int:id>", methods=["POST"])
def edit_package(id):
    if session.get("role") != "admin":
        return jsonify({"success": False, "message": "Không có quyền truy cập!"})

    data = request.form
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE packages
        SET name=%s, price=%s, resolution=%s, quality=%s,
            devices_supported=%s, screens=%s, downloads=%s, duration_days=%s
        WHERE package_id=%s
    """, (
        data.get("name"), data.get("price"), data.get("resolution"),
        data.get("quality"), data.get("devices_supported"),
        data.get("screens"), data.get("downloads"), data.get("duration_days"), id
    ))
    conn.commit()
    conn.close()

    return jsonify({"success": True})


# @app.route("/admin/api/delete_package/<int:id>", methods=["POST"])
# def delete_package(id):
#     # ✅ Chỉ admin mới được xóa
#     if session.get("role") != "admin":
#         return jsonify({"success": False, "message": "Không có quyền truy cập!"})
#
#     conn = get_db_connection()
#     cursor = conn.cursor()
#
#     try:
#         # 🧩 Kiểm tra gói có tồn tại không
#         cursor.execute("SELECT name FROM packages WHERE package_id = %s", (id,))
#         package = cursor.fetchone()
#         if not package:
#             return jsonify({"success": False, "message": "❌ Gói không tồn tại!"})
#
#         # ⚠️ Kiểm tra gói có được người dùng sử dụng không
#         cursor.execute("SELECT COUNT(*) FROM users WHERE package_id = %s", (id,))
#         user_count = cursor.fetchone()[0]
#
#         # ⚠️ Kiểm tra gói có giao dịch thanh toán nào không
#         cursor.execute("SELECT COUNT(*) FROM payments WHERE package_id = %s", (id,))
#         payment_count = cursor.fetchone()[0]
#
#         # 🚫 Nếu gói đang có người dùng hoặc đã có giao dịch → Không cho xóa
#         if user_count > 0 or payment_count > 0:
#             return jsonify({
#                 "success": False,
#                 "message": f"❌ Không thể xóa gói '{package[0]}' vì có {user_count} người dùng hoặc {payment_count} giao dịch liên quan."
#             })
#
#         # ✅ Nếu không có ràng buộc, cho phép xóa
#         cursor.execute("DELETE FROM packages WHERE package_id = %s", (id,))
#         conn.commit()
#
#         return jsonify({"success": True, "message": f"✅ Đã xóa gói '{package[0]}' thành công!"})
#
#     except Exception as e:
#         print("❌ Lỗi khi xóa gói:", e)
#         conn.rollback()
#         return jsonify({"success": False, "message": "Lỗi hệ thống khi xóa gói."})
#
#     finally:
#         cursor.close()
#         conn.close()
@app.route("/admin/api/delete_package/<int:id>", methods=["POST"])
def delete_package(id):
    if session.get("role") != "admin":
        return jsonify({"success": False, "message": "Không có quyền truy cập!"})

    data = request.get_json() or {}
    action = data.get("action", "discontinue")  # discontinue, migrate, force_delete
    replacement_id = data.get("replacement_package_id")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Lấy thông tin gói
        cursor.execute("SELECT * FROM packages WHERE package_id = %s", (id,))
        package = cursor.fetchone()

        if not package:
            return jsonify({"success": False, "message": "❌ Gói không tồn tại!"})

        # Kiểm tra số lượng người dùng
        cursor.execute("SELECT COUNT(*) as count FROM users WHERE package_id = %s", (id,))
        user_count = cursor.fetchone()['count']

        # Kiểm tra số lượng giao dịch
        cursor.execute("SELECT COUNT(*) as count FROM payments WHERE package_id = %s", (id,))
        payment_count = cursor.fetchone()['count']

        package_name = package['name']

        # Xử lý theo action được chọn
        if action == "migrate" and replacement_id and user_count > 0:
            # ===== CHUYỂN NGƯỜI DÙNG SANG GÓI MỚI =====
            # Kiểm tra gói thay thế có tồn tại không
            cursor.execute("SELECT name FROM packages WHERE package_id = %s", (replacement_id,))
            replacement_package = cursor.fetchone()

            if not replacement_package:
                return jsonify({"success": False, "message": "❌ Gói thay thế không tồn tại!"})

            # 1. Chuyển tất cả người dùng sang gói mới
            cursor.execute("""
                UPDATE users 
                SET package_id = %s 
                WHERE package_id = %s
            """, (replacement_id, id))

            # 2. Cập nhật trạng thái gói cũ
            cursor.execute("""
                UPDATE packages 
                SET status = 'discontinued', 
                    available_for_new_users = FALSE,
                    name = CONCAT(name, ' (DISCONTINUED)')
                WHERE package_id = %s
            """, (id,))

            conn.commit()

            # Ghi log hoạt động
            log_activity(
                session.get("user_id"),
                session.get("username"),
                f"Đã chuyển {user_count} người dùng từ gói '{package_name}' sang gói '{replacement_package['name']}' và đánh dấu gói cũ ngừng kinh doanh"
            )

            return jsonify({
                "success": True,
                "type": "migrate",
                "user_count": user_count,
                "message": f"✅ Đã chuyển {user_count} người dùng sang gói '{replacement_package['name']}' và đánh dấu gói '{package_name}' ngừng kinh doanh."
            })

        elif action == "force_delete" and user_count == 0:
            # ===== XÓA HOÀN TOÀN (chỉ khi không có người dùng) =====
            cursor.execute("DELETE FROM packages WHERE package_id = %s", (id,))
            conn.commit()

            log_activity(
                session.get("user_id"),
                session.get("username"),
                f"Đã xóa hoàn toàn gói '{package_name}' (ID: {id})"
            )

            return jsonify({
                "success": True,
                "type": "hard_delete",
                "message": f"✅ Đã xóa hoàn toàn gói '{package_name}'."
            })

        else:
            # ===== MẶC ĐỊNH: ĐÁNH DẤU NGỪNG KINH DOANH (GRANDFATHERING) =====
            # 1. Đánh dấu gói là discontinued và không cho người dùng mới
            cursor.execute("""
                UPDATE packages 
                SET status = 'discontinued', 
                    available_for_new_users = FALSE
                WHERE package_id = %s
            """, (id,))

            # 2. Thêm dấu hiệu nhận biết trong tên (tùy chọn)
            if not package['name'].endswith(' (DISCONTINUED)'):
                cursor.execute("""
                    UPDATE packages 
                    SET name = CONCAT(name, ' (DISCONTINUED)')
                    WHERE package_id = %s
                """, (id,))

            conn.commit()

            # Ghi log
            action_text = "Đánh dấu ngừng kinh doanh"
            if user_count > 0:
                action_text += f" (vẫn giữ {user_count} người dùng hiện tại)"

            log_activity(
                session.get("user_id"),
                session.get("username"),
                f"{action_text} gói '{package_name}' (ID: {id})"
            )

            message = f"✅ Gói '{package_name}' đã được đánh dấu 'Ngừng kinh doanh'."
            if user_count > 0:
                message += f"\n\n📊 {user_count} người dùng hiện tại vẫn được tiếp tục sử dụng gói này (Grandfathering)."
                message += f"\n⚠️ Gói sẽ không hiển thị cho người dùng mới đăng ký."

            return jsonify({
                "success": True,
                "type": "discontinue",
                "user_count": user_count,
                "message": message
            })

    except Exception as e:
        print("❌ Lỗi khi xử lý gói:", e)
        conn.rollback()
        return jsonify({"success": False, "message": f"Lỗi hệ thống: {str(e)}"})

    finally:
        cursor.close()
        conn.close()

# ===================== QUẢN LÝ TÀI KHOẢN NGÂN HÀNG =====================
@app.route("/admin/bank_accounts")
def admin_bank_accounts():
    if session.get("role") != "admin":
        return redirect(url_for("login"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM payment_info ORDER BY created_at DESC")
    banks = cursor.fetchall()
    conn.close()

    return render_template("admin_bank_accounts.html", banks=banks)


@app.route("/admin/api/add_bank_account", methods=["POST"])
def add_bank_account():
    if session.get("role") != "admin":
        return jsonify({"success": False, "message": "Không có quyền truy cập!"})

    data = request.get_json()
    bank_name = data.get("bank_name")
    account_name = data.get("account_name")
    account_number = data.get("account_number")

    if not bank_name or not account_name or not account_number:
        return jsonify({"success": False, "message": "Vui lòng nhập đầy đủ thông tin."})

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO payment_info (bank_name, account_name, account_number) VALUES (%s, %s, %s)",
        (bank_name, account_name, account_number)
    )
    conn.commit()
    conn.close()
    return jsonify({"success": True})


@app.route("/admin/api/update_bank_account/<int:id>", methods=["POST"])
def update_bank_account(id):
    if session.get("role") != "admin":
        return jsonify({"success": False, "message": "Không có quyền truy cập!"})

    data = request.get_json()
    bank_name = data.get("bank_name")
    account_name = data.get("account_name")
    account_number = data.get("account_number")

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE payment_info SET bank_name=%s, account_name=%s, account_number=%s WHERE id=%s",
        (bank_name, account_name, account_number, id)
    )
    conn.commit()
    conn.close()
    return jsonify({"success": True})


@app.route("/admin/api/delete_bank_account/<int:id>", methods=["POST"])
def delete_bank_account(id):
    if session.get("role") != "admin":
        return jsonify({"success": False, "message": "Không có quyền truy cập!"})

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM payment_info WHERE id=%s", (id,))
    conn.commit()
    conn.close()
    return jsonify({"success": True})


@app.route("/api/rating-form-status", methods=["GET", "POST"])
def rating_form_status():
    if request.method == "GET":
        status = get_setting("rating_form_status")
        return jsonify({"status": status})

    elif request.method == "POST":
        data = request.get_json()
        new_status = data.get("status", "off")
        success = set_setting("rating_form_status", new_status)
        return jsonify({"success": success})

@app.route('/rate_movie', methods=['POST'])
def rate_movie():
    """API cho phép người dùng đánh giá phim kèm bình luận, kiểm tra tránh trùng lặp"""

    if "user_id" not in session:
        return jsonify({"success": False, "message": "🔒 You need to be logged in to review movies!"})

    data = request.json
    user_id = session["user_id"]
    username = session.get("username", "Unknown")
    movie_title = data.get("movie", "").strip().lower()
    rating = data.get("rating")
    comment = data.get("comment", "").strip()

    try:
        rating = float(rating)
        if rating < 0.5 or rating > 5.0:
            return jsonify({"success": False, "message": "⚠️ Rating phải trong khoảng 0.5 - 5.0!"})
    except (ValueError, TypeError):
        return jsonify({"success": False, "message": "⚠️ Rating không hợp lệ!"})

    conn = get_db_connection()
    cursor = conn.cursor(buffered=True)

    try:
        # Tìm movieId từ title
        cursor.execute("SELECT movieId, title FROM movies WHERE LOWER(title) COLLATE utf8mb4_general_ci = %s", (movie_title,))
        movie = cursor.fetchone()

        if movie:
            movie_id, actual_title = movie

            # Kiểm tra xem user đã đánh giá phim này chưa
            cursor.execute("SELECT ratingId, rating, comment FROM ratings WHERE userId = %s AND movieId = %s", (user_id, movie_id))
            existing_rating = cursor.fetchone()

            if existing_rating:
                rating_id, old_rating, old_comment = existing_rating
                # Cập nhật đánh giá cũ
                cursor.execute(
                    "UPDATE ratings SET rating = %s, comment = %s, timestamp = NOW() WHERE ratingId = %s",
                    (rating, comment if comment else None, rating_id)
                )
                action = "cập nhật"
            else:
                # Thêm đánh giá mới
                cursor.execute(
                    "INSERT INTO ratings (userId, movieId, rating, comment, timestamp) VALUES (%s, %s, %s, %s, NOW())",
                    (user_id, movie_id, rating, comment if comment else None)
                )
                action = "thêm"

            # Ghi log hoạt động
            try:
                cursor.execute(
                    "INSERT INTO activity_logs (userId, username, action, timestamp) VALUES (%s, %s, %s, NOW())",
                    (user_id, username, f"đã {action} đánh giá {rating} sao cho phim '{actual_title}'")
                )
            except Exception as log_error:
                print(f"⚠️ Không thể ghi activity log: {log_error}")

            conn.commit()

            print(f"✅ Đã {action} đánh giá: {actual_title} - {rating} sao (User {user_id})")

            # Clear cache để recommendations được tính lại
            try:
                get_tfidf_matrix.cache_clear()
                get_item_latents.cache_clear()
                get_popularity_rank.cache_clear()
                _cached_movies_data.cache_clear()
                print("🔄 Đã clear cache recommendations")
            except Exception as cache_error:
                print(f"⚠️ Lỗi khi clear cache: {cache_error}")

            message = f"✅ Đã {action} đánh giá '{actual_title}' với {rating} sao!"
            if comment:
                message += f" Bình luận: '{comment}'"

            return jsonify({
                "success": True,
                "message": message,
                "action": action,
                "comment": comment
            })

        return jsonify({"success": False, "message": f"⚠️ Phim '{movie_title}' không tồn tại trong hệ thống!"})

    except mysql.connector.Error as e:
        conn.rollback()
        print(f"🔥 Lỗi database trong rate_movie: {e}")
        return jsonify({"success": False, "message": f"Lỗi database: {e}"})

    except Exception as e:
        conn.rollback()
        print(f"🔥 Lỗi không xác định trong rate_movie: {e}")
        return jsonify({"success": False, "message": f"Lỗi server: {e}"})

    finally:
        cursor.close()
        conn.close()

@app.route('/api/coming_soon')
def coming_soon():
    today = datetime.now().date()

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT movieId, title, release_date, overview,
                   poster_url, poster_update
            FROM movies
            WHERE release_date > %s
            ORDER BY release_date ASC
            LIMIT 20
        """, (today,))
        movies = cursor.fetchall()

        for movie in movies:
            # ✅ Ưu tiên poster_update trước
            poster_url = movie.get("poster_update") or movie.get("poster_url")

            if not poster_url or poster_url.strip() == "":
                # Nếu chưa có poster thì gọi TMDb API
                details = get_movie_details(movie["title"])
                poster_url = details.get("poster", "https://via.placeholder.com/200x280?text=No+Image")

                # Cập nhật poster_url để cache lại vào DB
                cursor.execute("UPDATE movies SET poster_url = %s WHERE movieId = %s", (poster_url, movie["movieId"]))
                conn.commit()

            movie["poster"] = poster_url  # Trả về field "poster" thống nhất cho FE

        return jsonify(movies)

    except Exception as e:
        return jsonify({"error": str(e)})
    finally:
        cursor.close()
        conn.close()

@app.route('/top_rated_movies', methods=['GET'])
def top_rated_movies():
    """Lấy 10 phim thịnh hành nhất và cache poster vào DB nếu chưa có"""

    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        query = """
            SELECT
                m.movieId,
                m.title,
                m.genres,
                m.overview,
                m.vote_count,
                m.popularity,
                m.poster_url,
                m.poster_update,
                AVG(r.rating) AS avg_rating
            FROM movies m
            LEFT JOIN ratings r ON m.movieId = r.movieId
            WHERE m.vote_count >= 500
            GROUP BY m.movieId
            ORDER BY m.popularity DESC
            LIMIT 10;
        """
        cursor.execute(query)
        movies = cursor.fetchall()

        if not movies:
            return jsonify([])

        top_movies = []
        for movie in movies:
            movie_id, title, genres, overview, vote_count, popularity, poster_url, poster_update, avg_rating = movie

            # Ưu tiên poster_update > poster_url
            final_poster = poster_update or poster_url

            # ✅ Đảm bảo có poster (nếu hỏng sẽ tự sửa nền)
            final_poster = ensure_poster(movie_id, title, final_poster)

            top_movies.append({
                "movieId": movie_id,
                "title": title,
                "genres": genres,
                "description": overview,
                "rating": round(avg_rating or 0.0, 2),
                "num_ratings": vote_count,
                "popularity": round(popularity, 2),
                "poster": final_poster
            })

        return jsonify(top_movies)

    except mysql.connector.Error as e:
        return jsonify({"error": f"Lỗi database: {e}"}), 500

    finally:
        cursor.close()
        conn.close()

@app.route('/admin/api/get_top_rated_status', methods=['GET'])
def api_get_top_rated_status():
    status = get_setting("top_rated_status")
    return jsonify({'status': status})

@app.route('/admin/api/set_top_rated_status', methods=['POST'])
def api_set_top_rated_status():
    data = request.get_json()
    new_status = data.get('status')
    if new_status not in ['on', 'off']:
        return jsonify({'success': False, 'message': 'Invalid status'})

    success = set_setting("top_rated_status", new_status)
    return jsonify({'success': success})

# ==============================
# FAVORITES HANDLER - MOVIEID ONLY
# ==============================

@app.route('/favorites/check', methods=['POST'])
def check_favorite():
    """Kiểm tra phim đã được yêu thích chưa"""
    user_id = session.get('user_id')
    data = request.get_json()
    movie_id = data.get('movieId')

    if not user_id:
        return jsonify({'error': 'Thiếu user'}), 400
    if not movie_id:
        return jsonify({'error': 'Thiếu movieId'}), 400

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT 1 FROM favorites WHERE userId = %s AND movieId = %s", (user_id, movie_id))
    result = cursor.fetchone()
    cursor.close()
    conn.close()

    return jsonify({'isFavorite': bool(result)})


@app.route('/favorites/add', methods=['POST'])
def add_favorite():
    """Thêm phim vào danh sách yêu thích"""
    user_id = session.get('user_id')
    data = request.get_json()
    movie_id = data.get('movieId')

    if not user_id:
        return jsonify({'error': 'Chưa đăng nhập'}), 401
    if not movie_id:
        return jsonify({'error': 'Thiếu movieId'}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    # ✅ Chèn nếu chưa có
    cursor.execute("""
        INSERT IGNORE INTO favorites (userId, movieId)
        VALUES (%s, %s)
    """, (user_id, movie_id))
    conn.commit()

    # ✅ Cập nhật poster nếu cần
    cursor.execute("SELECT poster_url, title FROM movies WHERE movieId = %s", (movie_id,))
    row = cursor.fetchone()

    if row:
        poster_url, title = row
        if not poster_url or poster_url.strip() == "":
            try:
                # ⚡ Dùng ensure_poster thay vì fetch_tmdb
                new_poster_url = ensure_poster(movie_id, title, poster_url)
                cursor.execute("UPDATE movies SET poster_url = %s WHERE movieId = %s", (new_poster_url, movie_id))
                conn.commit()
            except Exception as e:
                print(f"⚠️ Không thể cập nhật poster_url cho movieId {movie_id}: {e}")

    cursor.close()
    conn.close()

    return jsonify({'status': 'added'})


@app.route('/favorites/remove', methods=['POST'])
def remove_favorite():
    """Xóa phim khỏi danh sách yêu thích"""
    user_id = session.get('user_id')
    data = request.get_json()
    movie_id = data.get('movieId')

    if not user_id:
        return jsonify({'error': 'Chưa đăng nhập'}), 401
    if not movie_id:
        return jsonify({'error': 'Thiếu movieId'}), 400

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        DELETE FROM favorites
        WHERE userId = %s AND movieId = %s
    """, (user_id, movie_id))
    conn.commit()
    cursor.close()
    conn.close()

    return jsonify({'status': 'removed'})


@app.route('/favorites')
def show_favorites_page():
    """Trang danh sách phim yêu thích"""
    user_id = session.get('user_id')
    if not user_id:
        return redirect('/login')
    return render_template('favorites.html')


@app.route('/api/favorites')
def get_favorites_api():
    """API trả về danh sách phim yêu thích của người dùng, có đảm bảo poster hợp lệ"""
    user_id = session.get('user_id')
    if not user_id:
        print("⚠️ Không có session user_id!")
        return jsonify({"error": "Not logged in"}), 401

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT 
                m.movieId, 
                m.title, 
                m.genres, 
                m.overview, 
                m.release_date, 
                m.vote_average, 
                m.poster_url, 
                m.poster_update
            FROM favorites f
            JOIN movies m ON f.movieId = m.movieId
            WHERE f.userId = %s
        """, (user_id,))
        rows = cursor.fetchall()

        favorites = []
        for movie in rows:
            movie_id = movie["movieId"]
            title = movie["title"]
            overview = movie.get("overview") or ""
            genres = movie.get("genres") or ""
            release_date = movie.get("release_date")
            vote_average = movie.get("vote_average") or 0.0

            # ⚡ Ưu tiên poster_update > poster_url
            current_poster = movie.get("poster_update") or movie.get("poster_url")

            # ✅ Đảm bảo ảnh hợp lệ, nếu thiếu sẽ tự gọi TMDb qua ensure_poster()
            final_poster = ensure_poster(movie_id, title, current_poster)

            favorites.append({
                "movieId": movie_id,
                "title": title,
                "genres": genres,
                "overview": overview,
                "release_date": release_date,
                "vote_average": vote_average,
                "poster": final_poster
            })

        print(f"✅ Số lượng favorites: {len(favorites)}")
        for f in favorites:
            print(f)

        return jsonify(favorites)

    except Exception as e:
        print(f"🔥 Lỗi trong /api/favorites: {e}")
        return jsonify({"error": str(e)}), 500

    finally:
        cursor.close()
        conn.close()



@app.route('/api/movies/by_release', methods=['GET'])
def get_movies_by_release():
    release_group = request.args.get('group')  # "2020s", "2010s", etc.

    if not release_group:
        return jsonify({"error": "Missing group parameter"}), 400

    year_ranges = {
        "2020s": (2020, 2029),
        "2010s": (2010, 2019),
        "2000s": (2000, 2009),
        "Before 2000": (0, 1999)
    }

    if release_group not in year_ranges:
        return jsonify({"error": "Invalid release group"}), 400

    start_year, end_year = year_ranges[release_group]

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        query = """
            SELECT 
                movieId, 
                title, 
                genres, 
                overview, 
                release_date, 
                vote_average, 
                poster_url, 
                poster_update
            FROM movies
            WHERE YEAR(release_date) BETWEEN %s AND %s
            ORDER BY vote_count DESC
            LIMIT 10
        """
        cursor.execute(query, (start_year, end_year))
        rows = cursor.fetchall()

        results = []
        for movie in rows:
            movie_id = movie["movieId"]
            title = movie["title"]
            overview = movie.get("overview") or ""
            genres = movie.get("genres") or ""
            release_date = movie.get("release_date")
            vote_average = movie.get("vote_average") or 0.0

            # ⚡ Ưu tiên poster_update > poster_url
            current_poster = movie.get("poster_update") or movie.get("poster_url")

            # ✅ Đảm bảo poster hợp lệ, giống favorites
            try:
                final_poster = ensure_poster(movie_id, title, current_poster)
            except Exception as e:
                print(f"⚠️ Lỗi ensure_poster cho movieId={movie_id}: {e}")
                final_poster = "https://via.placeholder.com/200x280?text=No+Image"

            results.append({
                "movieId": movie_id,
                "title": title,
                "genres": genres,
                "overview": overview,
                "release_date": release_date.isoformat() if release_date else None,
                "vote_average": vote_average,
                "poster": final_poster
            })

        print(f"✅ /api/movies/by_release trả về {len(results)} phim cho nhóm {release_group}")
        return jsonify(results)

    except Exception as e:
        print(f"🔥 Lỗi trong /api/movies/by_release: {e}")
        return jsonify({"error": str(e)}), 500

    finally:
        cursor.close()
        conn.close()


@app.route('/api/movies/by_duration', methods=['GET'])
def get_movies_by_duration():
    duration_group = request.args.get('group')

    if not duration_group:
        return jsonify({"error": "Missing group parameter"}), 400

    duration_ranges = {
        "Under 90 mins": (0, 90),
        "90–120 mins": (90, 120),
        "Over 120 mins": (120, 1000)
    }

    if duration_group not in duration_ranges:
        return jsonify({"error": "Invalid duration group"}), 400

    min_minutes, max_minutes = duration_ranges[duration_group]

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        query = """
            SELECT 
                movieId, title, genres, overview, release_date, 
                vote_average, runtime, poster_url, poster_update
            FROM movies
            WHERE runtime BETWEEN %s AND %s
            ORDER BY vote_count DESC
            LIMIT 10
        """
        cursor.execute(query, (min_minutes, max_minutes))
        rows = cursor.fetchall()

        results = []
        for movie in rows:
            movie_id = movie["movieId"]
            title = movie["title"]
            overview = movie.get("overview") or ""
            genres = movie.get("genres") or ""
            release_date = movie.get("release_date")
            vote_average = movie.get("vote_average") or 0.0
            runtime = movie.get("runtime") or 0

            # ⚡ Ưu tiên poster_update > poster_url
            current_poster = movie.get("poster_update") or movie.get("poster_url")

            # ✅ Đảm bảo poster hợp lệ
            try:
                final_poster = ensure_poster(movie_id, title, current_poster)
            except Exception as e:
                print(f"⚠️ Lỗi ensure_poster cho movieId={movie_id}: {e}")
                final_poster = "https://via.placeholder.com/200x280?text=No+Image"

            results.append({
                "movieId": movie_id,
                "title": title,
                "genres": genres,
                "overview": overview,
                "release_date": release_date.isoformat() if release_date else None,
                "vote_average": vote_average,
                "runtime": runtime,
                "poster": final_poster  # 🔥 CHUẨN HÓA key
            })

        print(f"✅ /api/movies/by_duration trả về {len(results)} phim cho nhóm {duration_group}")
        return jsonify(results)

    except Exception as e:
        print(f"🔥 Lỗi trong /api/movies/by_duration: {e}")
        return jsonify({"error": str(e)}), 500

    finally:
        cursor.close()
        conn.close()


@app.route('/api/movies/by_studio', methods=['GET'])
def get_movies_by_studio():
    studio = request.args.get('group')  # ví dụ: "Lucasfilm"

    if not studio:
        return jsonify({"error": "Missing group parameter"}), 400

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        query = """
            SELECT 
                movieId, title, genres, overview, release_date, 
                vote_average, runtime, poster_url, poster_update
            FROM movies
            WHERE production_companies LIKE %s
            ORDER BY vote_count DESC
            LIMIT 10
        """
        cursor.execute(query, (f"%{studio}%",))
        rows = cursor.fetchall()

        results = []
        for movie in rows:
            movie_id = movie["movieId"]
            title = movie["title"]
            overview = movie.get("overview") or ""
            genres = movie.get("genres") or ""
            release_date = movie.get("release_date")
            vote_average = movie.get("vote_average") or 0.0

            # ⚡ Ưu tiên poster_update > poster_url
            current_poster = movie.get("poster_update") or movie.get("poster_url")

            # ✅ Đảm bảo poster hợp lệ
            try:
                final_poster = ensure_poster(movie_id, title, current_poster)
            except Exception as e:
                print(f"⚠️ Lỗi ensure_poster cho movieId={movie_id}: {e}")
                final_poster = "https://via.placeholder.com/200x280?text=No+Image"

            results.append({
                "movieId": movie_id,
                "title": title,
                "overview": overview,
                "release_date": release_date.isoformat() if release_date else None,
                "vote_average": vote_average,
                "genres": genres,
                "poster": final_poster  # 🔥 CHUẨN key để frontend hiển thị đúng
            })

        print(f"✅ /api/movies/by_studio: {len(results)} phim ({studio})")
        return jsonify(results)

    except Exception as e:
        print(f"🔥 Lỗi trong /api/movies/by_studio: {e}")
        return jsonify({"error": str(e)}), 500

    finally:
        cursor.close()
        conn.close()


@app.route('/api/movies/by_country', methods=['GET'])
def get_movies_by_country():
    country = request.args.get('group')

    if not country:
        return jsonify({"error": "Missing group parameter"}), 400

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        query = """
            SELECT 
                movieId, title, genres, overview, release_date, 
                vote_average, runtime, poster_url, poster_update
            FROM movies
            WHERE production_countries LIKE %s
            ORDER BY vote_count DESC
            LIMIT 10
        """
        cursor.execute(query, (f"%{country}%",))
        rows = cursor.fetchall()

        results = []
        for movie in rows:
            movie_id = movie["movieId"]
            title = movie["title"]
            overview = movie.get("overview") or ""
            genres = movie.get("genres") or ""
            release_date = movie.get("release_date")
            vote_average = movie.get("vote_average") or 0.0

            # ⚡ Ưu tiên poster_update > poster_url
            current_poster = movie.get("poster_update") or movie.get("poster_url")

            # ✅ Đảm bảo poster hợp lệ
            try:
                final_poster = ensure_poster(movie_id, title, current_poster)
            except Exception as e:
                print(f"⚠️ Lỗi ensure_poster cho movieId={movie_id}: {e}")
                final_poster = "https://via.placeholder.com/200x280?text=No+Image"

            results.append({
                "movieId": movie_id,
                "title": title,
                "overview": overview,
                "release_date": release_date.isoformat() if release_date else None,
                "vote_average": vote_average,
                "genres": genres,
                "poster": final_poster  # 🔥 dùng key thống nhất
            })

        print(f"✅ /api/movies/by_country: {len(results)} phim ({country})")
        return jsonify(results)

    except Exception as e:
        print(f"🔥 Lỗi trong /api/movies/by_country: {e}")
        return jsonify({"error": str(e)}), 500

    finally:
        cursor.close()
        conn.close()


@app.route('/get_reviews', methods=['GET'])
def get_reviews():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        query = """
            SELECT r.movieId, r.rating, r.comment, r.timestamp,
                   m.title, m.overview, m.genres, m.release_date,
                   m.runtime, m.vote_average, m.vote_count,
                   m.poster_url, m.poster_update, m.video_url,
                   u.username
            FROM ratings r
            JOIN movies m ON r.movieId = m.movieId
            JOIN users u ON r.userId = u.userId
            ORDER BY r.timestamp DESC
            LIMIT 10
        """
        cursor.execute(query)
        reviews = cursor.fetchall()

        if not reviews:
            return jsonify({"success": True, "reviews": []})

        for review in reviews:
            movie_id = review["movieId"]
            title = review.get("title", "")
            current_poster = review.get("poster_update") or review.get("poster_url")

            # ✅ Đảm bảo poster hợp lệ (tự động sửa nền nếu hỏng)
            final_poster = ensure_poster(movie_id, title, current_poster)

            # ✅ Fallback video (để không lỗi thẻ <video>)
            final_video = review.get("video_url") or "/static/movies/Minions_2015.mp4"

            # ✅ Cập nhật lại field cho frontend
            review["poster"] = final_poster
            review["video_url"] = final_video

        return jsonify({"success": True, "reviews": reviews})

    except mysql.connector.Error as e:
        return jsonify({"success": False, "message": f"Lỗi database: {e}"}), 500

    finally:
        cursor.close()
        conn.close()

@app.route("/api/public_reviews", methods=["GET"])
def public_reviews():
    movie_id = request.args.get("movie_id")
    tmdb_id = request.args.get("tmdb_id")
    print("📥 Nhận request:", movie_id or tmdb_id)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        if movie_id:
            movie_id = int(movie_id)
        elif tmdb_id:
            tmdb_id = int(tmdb_id)
            cursor.execute("SELECT movieId FROM movies WHERE tmdbId = %s", (tmdb_id,))
            result = cursor.fetchone()
            if result:
                movie_id = result["movieId"]
            else:
                return jsonify({"success": True, "reviews": []})  # Không có phim nào
        else:
            return jsonify({"success": False, "message": "Thiếu movie_id hoặc tmdb_id"}), 400

        query = """
            SELECT u.username, r.rating, r.comment, r.timestamp, r.ratingId,
                   (SELECT COUNT(*) FROM review_likes WHERE ratingId = r.ratingId) AS likes
            FROM ratings r
            JOIN users u ON r.userId = u.userId
            WHERE r.movieId = %s and  r.hidden = FALSE
            ORDER BY r.timestamp DESC
            LIMIT 10
        """
        cursor.execute(query, (movie_id,))
        reviews = cursor.fetchall()

        return jsonify({"success": True, "reviews": reviews})
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500
    finally:
        cursor.close()
        conn.close()

@app.route("/api/toggle_like", methods=["POST"])
def toggle_like():
    data = request.get_json()
    rating_id = data.get("rating_id")
    user_id = session.get("user_id")

    if not user_id:
        return jsonify({
            "success": False,
            "redirect_url": url_for("login_page")  # chuyển đến /login
        }), 401

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Kiểm tra đã Like chưa
        cursor.execute("SELECT * FROM review_likes WHERE userId=%s AND ratingId=%s", (user_id, rating_id))
        existing = cursor.fetchone()

        if existing:
            # Hủy like
            cursor.execute("DELETE FROM review_likes WHERE userId=%s AND ratingId=%s", (user_id, rating_id))
            conn.commit()
            return jsonify({"success": True, "liked": False})
        else:
            # Thêm like
            cursor.execute("INSERT INTO review_likes (userId, ratingId) VALUES (%s, %s)", (user_id, rating_id))
            conn.commit()
            return jsonify({"success": True, "liked": True})

    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500
    finally:
        cursor.close()
        conn.close()

@app.route("/api/review_likes", methods=["GET"])
def get_review_likes():
    rating_id = request.args.get("rating_id")

    if not rating_id:
        return jsonify({"success": False, "message": "Thiếu rating_id"}), 400

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT u.username
            FROM review_likes rl
            JOIN users u ON rl.userId = u.userId
            WHERE rl.ratingId = %s
        """, (rating_id,))
        users = cursor.fetchall()

        return jsonify({"success": True, "users": [u["username"] for u in users]})
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500
    finally:
        cursor.close()
        conn.close()

@app.route("/admin/api/get_recent_reviews_status", methods=["GET"])
def api_get_recent_reviews_status():
    return jsonify({"status":  get_setting("recent_reviews_status")})


@app.route("/admin/api/set_recent_reviews_status", methods=["POST"])
def api_set_recent_reviews_status():
    data = request.get_json()
    new_status = data.get("status")

    if new_status not in ["on", "off"]:
        return jsonify({"success": False, "message": "Trạng thái không hợp lệ!"})

    success = set_setting("recent_reviews_status", new_status)
    return jsonify({"success": success})

@app.route("/api/save_watch_history", methods=["POST"])
def save_watch_history():
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"success": False, "message": "Chưa đăng nhập"}), 401

    data = request.get_json()
    movie_id = data.get("movie_id")

    if not movie_id:
        return jsonify({"success": False, "message": "Thiếu movie_id"}), 400

    try:
        with engine.begin() as conn:
            query = """
                INSERT INTO watch_history (userId, movieId)
                VALUES (:user_id, :movie_id)
                ON DUPLICATE KEY UPDATE watched_at = CURRENT_TIMESTAMP
            """
            conn.execute(text(query), {"user_id": user_id, "movie_id": movie_id})

        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500

@app.route("/api/watch_history", methods=["GET"])
def watch_history():
    """API trả về danh sách phim đã xem của người dùng, có đảm bảo poster hợp lệ"""
    user_id = session.get("user_id")
    if not user_id:
        return jsonify([])

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # 🎬 Lấy danh sách phim đã xem
        cursor.execute("""
            SELECT 
                m.movieId,
                m.title,
                m.genres,
                m.overview,
                m.release_date,
                m.vote_average,
                m.poster_url,
                m.poster_update,
                m.tmdbId,
                h.watched_at
            FROM watch_history h
            JOIN movies m ON h.movieId = m.movieId
            WHERE h.userId = %s
            ORDER BY h.watched_at DESC
            LIMIT 20
        """, (user_id,))
        rows = cursor.fetchall()

        watch_history_list = []

        for movie in rows:
            movie_id = movie["movieId"]
            title = movie["title"]
            overview = movie.get("overview") or ""
            genres = movie.get("genres") or ""
            release_date = movie.get("release_date")
            vote_average = movie.get("vote_average") or 0.0
            tmdb_id = movie.get("tmdbId")

            # ⚡ Ưu tiên poster_update > poster_url
            current_poster = movie.get("poster_update") or movie.get("poster_url")

            # ✅ Đảm bảo có poster hợp lệ
            final_poster = ensure_poster(movie_id, title, current_poster)

            # ✅ Nếu vẫn không có ảnh → thử gọi TMDb API
            if (not final_poster or "placeholder" in final_poster) and tmdb_id:
                try:
                    tmdb_url = f"http://localhost:5000/movie_details_by_tmdb/{tmdb_id}"
                    tmdb_response = requests.get(tmdb_url)
                    if tmdb_response.status_code == 200:
                        tmdb_data = tmdb_response.json()
                        tmdb_poster = tmdb_data.get("poster")
                        if tmdb_poster:
                            final_poster = tmdb_poster
                except Exception as e:
                    print(f"⚠️ Lỗi gọi TMDb API cho tmdbId={tmdb_id}: {e}")

            # ✅ Fallback nếu không có ảnh thật
            if not final_poster:
                final_poster = "https://via.placeholder.com/200x280?text=No+Image"

            watch_history_list.append({
                "movieId": movie_id,
                "title": title,
                "genres": genres,
                "overview": overview,
                "release_date": release_date,
                "vote_average": vote_average,
                "poster": final_poster,
                "watched_at": movie["watched_at"]
            })

        print(f"✅ Số lượng phim trong lịch sử xem: {len(watch_history_list)}")
        return jsonify(watch_history_list)

    except Exception as e:
        print(f"🔥 Lỗi trong /api/watch_history: {e}")
        return jsonify({"error": str(e)}), 500

    finally:
        cursor.close()
        conn.close()


@app.route("/watch_history")
def watch_history_page():
    if not session.get("user_id"):
        return redirect("/login")
    return render_template("watch_history.html")

@app.route('/buy_package', methods=['POST'])
def buy_package():
    data = request.json
    # user_id = data.get("userId")
    user_id = session.get("user_id")
    package_id = data.get("packageId")

    if not user_id or not package_id:
        return jsonify({"success": False, "message": "Thiếu thông tin!"}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        # Kiểm tra gói có tồn tại
        cursor.execute("SELECT package_id FROM packages WHERE package_id = %s", (package_id,))
        package = cursor.fetchone()
        if not package:
            return jsonify({"success": False, "message": "Gói không tồn tại!"})

        # Cập nhật user
        cursor.execute("UPDATE users SET package_id = %s WHERE userId = %s", (package_id, user_id))
        conn.commit()

        return jsonify({"success": True, "message": "✅ Mua gói thành công!"})

    except Exception as e:
        print("❌ Lỗi:", e)
        return jsonify({"success": False, "message": "Lỗi hệ thống"}), 500
    finally:
        cursor.close()
        conn.close()

def generate_qr(data: str):
    qr = qrcode.QRCode(
        version=1,
        box_size=10,
        border=5
    )
    qr.add_data(data)
    qr.make(fit=True)

    img = qr.make_image(fill="black", back_color="white")

    # Chuyển thành base64 để hiển thị trên HTML
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return base64.b64encode(buf.getvalue()).decode("utf-8")

# --- Trang chọn gói thanh toán ---
@app.route('/payment')
def payment_page():
    package_id = request.args.get("package")
    conn = get_db_connection()

    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM packages WHERE package_id = %s", (package_id,))
    pkg = cursor.fetchone()

    # Lấy thông tin tài khoản nhận tiền
    cursor.execute("SELECT * FROM payment_info LIMIT 1")
    pay_info = cursor.fetchone()

    cursor.close()
    conn.close()

    if not pkg:
        return "Package not found", 404

    # ✅ Lấy email từ session
    email = session.get("email") or session.get("payment_email") or session.get("pending_registration", {}).get("email")
    if not email:
        return redirect(url_for("login_page"))

    # --- Sinh QR code ---
    qr_content = f"Ngân hàng: {pay_info['bank_name']}\nChủ TK: {pay_info['account_name']}\nSố TK: {pay_info['account_number']}\nSố tiền: {pkg['price']}"
    qr_code = generate_qr(qr_content)

    return render_template("payment.html", package=pkg, email=email, pay_info=pay_info, qr_code=qr_code)

@app.route("/confirm_payment")
def confirm_payment():
    email = session.get("payment_email") or session.get("pending_registration", {}).get("email")
    amount = session.get("payment_amount")
    if not email or not amount:
        return "Chưa có thông tin thanh toán!", 400
    return render_template("confirm_payment.html", user_email=email, amount=amount)

@app.template_filter()
def currency_format(value):
    return "{:,.0f}".format(value).replace(",", ".") + " VND"

@app.route("/start_payment", methods=["POST"])
def start_payment():
    data = request.get_json()
    package_id = data.get("package_id")
    email = session.get("pending_registration", {}).get("email")


    if not package_id or not email:
        return jsonify({"success": False, "message": "Thiếu thông tin!"})

    # 🔎 Lấy thông tin gói từ DB
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM packages WHERE package_id = %s", (package_id,))
    pkg = cursor.fetchone()
    cursor.close()
    conn.close()

    if not pkg:
        return jsonify({"success": False, "message": "Không tìm thấy gói thanh toán!"})

    # Sinh OTP ngẫu nhiên 6 số
    otp = str(random.randint(100000, 999999))

    # ✅ Lưu OTP + thông tin vào session
    session["payment_otp"] = otp
    session["payment_email"] = email
    session["payment_package_id"] = package_id
    session["payment_amount"] = pkg["price"]
    session["payment_time"] = int(time.time())

    # Gửi email OTP bằng Flask-Mail
    try:
        msg = Message(
            subject="Mã OTP xác nhận thanh toán",
            recipients=[email]
        )
        msg.body = f"""
            Xin chào,
            
            Bạn vừa chọn gói {pkg['name']} với giá {pkg['price']} VND.
            Mã OTP của bạn là: {otp}
            
            OTP có hiệu lực trong 5 phút.
            Vui lòng không chia sẻ mã này với ai.
            
            Trân trọng,
            Movie System
        """
        mail.send(msg)

    except Exception as e:
        return jsonify({"success": False, "message": f"Lỗi gửi email: {e}"})

    return jsonify({"success": True, "message": "OTP đã được gửi tới email của bạn!"})

@app.route('/verify_payment_otp', methods=['POST'])
def verify_payment_otp():
    data = request.get_json()
    otp = data.get("otp")
    email = data.get("email")
    amount = data.get("amount")

    if not all([otp, email, amount]):
        return jsonify({"success": False, "message": "Thiếu thông tin."}), 400

    # Kiểm tra OTP hợp lệ
    if email != session.get("payment_email"):
        return jsonify({"success": False, "message": "Email không khớp."})

    if otp != session.get("payment_otp"):
        return jsonify({"success": False, "message": "❌ Mã OTP không đúng."})

    # ⚡️ Ép float để tránh lỗi "74000.00" vs "74000"
    try:
        if float(amount) != float(session.get("payment_amount", 0)):
            return jsonify({"success": False, "message": "Số tiền không khớp."}), 400
    except Exception:
        return jsonify({"success": False, "message": "Lỗi khi so sánh số tiền."}), 400

    if int(time.time()) - session.get("payment_time", 0) > 300:
        return jsonify({"success": False, "message": "OTP đã hết hạn."}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # ✅ Lấy thông tin đăng ký tạm
        reg_info = session.get("pending_registration")
        if not reg_info or reg_info["email"] != email:
            return jsonify({"success": False, "message": "Không tìm thấy thông tin đăng ký."}), 400

        # Lấy package_id từ bảng packages dựa trên amount (giá)
        cursor.execute("SELECT package_id FROM packages WHERE price = %s", (amount,))
        pkg = cursor.fetchone()

        if not pkg:
            return jsonify({"success": False, "message": "Không tìm thấy gói thanh toán."}), 404

        package_id = pkg["package_id"]

        # DEBUG: In ra thông tin package
        print(f"\n=== DEBUG PAYMENT ===")
        print(f"Email: {email}")
        print(f"Amount: {amount}")
        print(f"Found package_id: {package_id}")
        print(f"=====================\n")

        # Insert user vào DB VỚI PACKAGE_ID
        cursor.execute("""
            INSERT INTO users (username, password, email, is_paid, subscription_expiry, package_id) 
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (reg_info["username"], reg_info["password"], reg_info["email"], True, None, package_id))
        conn.commit()
        userId = cursor.lastrowid

        # Insert thanh toán
        cursor.execute(
            "INSERT INTO payments (userId, package_id, amount, status) VALUES (%s, %s, %s, %s)",
            (userId, package_id, amount, "success")
        )
        conn.commit()

        # Thêm thông báo
        add_notification_for_new_user(userId, reg_info["username"])

        cursor.close()
        conn.close()

        # ✅ Đăng nhập user vào session luôn
        session["logged_in"] = True
        session["user_id"] = userId
        session["username"] = reg_info["username"]
        session["email"] = reg_info["email"]

    except Exception as e:
        return jsonify({"success": False, "message": f"Lỗi DB: {e}"}), 500

    # Xóa session OTP và pending
    session.pop("pending_registration", None)
    session.pop("payment_otp", None)
    session.pop("payment_email", None)
    session.pop("payment_time", None)
    session.pop("payment_package_id", None)

    # Trả về kết quả
    return jsonify({
        "success": True,
        "message": "✅ Thanh toán thành công! Tài khoản đã được tạo và bạn đã đăng nhập.",
        "redirect": "/"
    })

@app.route('/api/start_watch_session', methods=['POST'])
def start_watch_session():
    user_id = session.get('user_id')
    data = request.json
    movie_id = data.get('movieId')
    total_duration = data.get('total_duration_seconds')
    device = data.get('device', 'web')
    ip_address = request.remote_addr

    # 🔹 Kiểm tra dữ liệu đầu vào
    if not user_id or not movie_id:
        return jsonify({'success': False, 'error': 'Missing user or movie ID'}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        # 🔹 Kiểm tra xem có session chưa kết thúc cho phim này hay không
        cursor.execute("""
            SELECT id FROM watch_sessions
            WHERE userId = %s AND movieId = %s AND end_time IS NULL
            ORDER BY start_time DESC LIMIT 1
        """, (user_id, movie_id))
        existing_session = cursor.fetchone()

        if existing_session:
            # 🔹 Nếu đã có session chưa kết thúc → dùng lại session đó
            session_id = existing_session[0]
            print(f"▶️ Đang tiếp tục session cũ: {session_id}")
        else:
            # 🔹 Nếu chưa có → tạo session mới
            cursor.execute("""
                INSERT INTO watch_sessions (userId, movieId, total_duration_seconds, device, ip_address, click_type)
                VALUES (%s, %s, %s, %s, %s, 'watch')
            """, (user_id, movie_id, total_duration, device, ip_address))
            conn.commit()
            session_id = cursor.lastrowid
            print(f"🆕 Tạo session mới: {session_id}")

        cursor.close()
        conn.close()

        return jsonify({'success': True, 'session_id': session_id})

    except Exception as e:
        conn.rollback()
        cursor.close()
        conn.close()
        print(f"🔥 Lỗi khi khởi tạo session xem phim: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/end_watch_session', methods=['POST'])
def end_watch_session():
    user_id = session.get('user_id')
    data = request.json
    session_id = data.get('session_id')
    last_position = data.get('last_position_seconds')
    duration = data.get('duration_seconds')

    if not user_id or not session_id:
        return jsonify({'success': False, 'error': 'Missing user/session info'}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        cursor.execute("""
                       UPDATE watch_sessions
                       SET end_time              = CURRENT_TIMESTAMP,
                           last_position_seconds = %s,
                           duration_seconds      = %s
                       WHERE id = %s
                         AND userId = %s
                       """, (last_position, duration, session_id, user_id))
        conn.commit()

        # 🔥 THÊM: Clear cache để recommendations được tính lại ngay
        try:
            get_tfidf_matrix.cache_clear()
            get_item_latents.cache_clear()
            get_popularity_rank.cache_clear()
            _cached_movies_data.cache_clear()
            print("🔄 Đã clear cache recommendations sau khi kết thúc watch session")
        except Exception as cache_error:
            print(f"⚠️ Lỗi khi clear cache: {cache_error}")

        return jsonify({'success': True})

    except Exception as e:
        conn.rollback()
        print(f"🔥 Lỗi khi kết thúc session: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        cursor.close()
        conn.close()

@app.route('/api/update_watch_history', methods=['POST'])
def update_watch_history():
    user_id = session.get('user_id')
    data = request.json
    movie_id = data.get('movieId')
    last_position = data.get('last_position_seconds', 0)
    total_duration = data.get('total_duration_seconds', 0)

    if not user_id or not movie_id:
        return jsonify({'success': False, 'error': 'Missing user or movie ID'}), 400

    try:
        # 🔹 Tính phần trăm tiến độ xem
        progress = round(min((float(last_position) / float(total_duration)) * 100, 100),
                         2) if total_duration > 0 else 0.0

        # 🔹 CẢI TIẾN: Tính điểm yêu thích ngầm với nhiều yếu tố
        inferred_rating = calculate_inferred_rating(
            progress=progress,
            last_position=last_position,
            total_duration=total_duration,
            user_id=user_id,
            movie_id=movie_id
        )

        conn = get_db_connection()
        cursor = conn.cursor()

        # ✅ Cập nhật hoặc chèn mới
        cursor.execute("""
                       INSERT INTO watch_history (userId, movieId,
                                                  last_position_seconds, total_duration_seconds,
                                                  watch_progress, inferred_rating)
                       VALUES (%s, %s, %s, %s, %s, %s) ON DUPLICATE KEY
                       UPDATE
                           last_position_seconds =
                       VALUES (last_position_seconds), total_duration_seconds =
                       VALUES (total_duration_seconds), watch_progress =
                       VALUES (watch_progress), inferred_rating =
                       VALUES (inferred_rating), last_updated = CURRENT_TIMESTAMP
                       """, (user_id, movie_id, last_position, total_duration, progress, inferred_rating))

        conn.commit()
        cursor.close()
        conn.close()

        return jsonify({
            'success': True,
            'watch_progress': progress,
            'inferred_rating': inferred_rating
        })

    except Exception as e:
        logging.exception("🔥 Error in /api/update_watch_history")
        return jsonify({'success': False, 'error': str(e)}), 500

def calculate_inferred_rating(progress, last_position, total_duration, user_id, movie_id):
    """
    Tính toán điểm yêu thích ngầm - ĐÃ TĂNG ĐỘ NHẠY
    """
    # 🔥 TĂNG ĐỘ NHẠY: Base rating cao hơn cho progress thấp
    base_rating = 1.5  # Tăng từ 1.0 lên 1.5

    # 1. Progress factor - tăng độ nhạy
    progress_factor = (progress / 100) * 3.0  # Tăng từ 2.5 lên 3.0

    # 2. Yếu tố thời lượng tuyệt đối đã xem (phút) - GIẢM NGƯỠNG
    minutes_watched = last_position / 60
    if minutes_watched >= 10:  # Giảm từ 30 xuống 10 phút
        duration_factor = 0.8
    elif minutes_watched >= 5:  # Giảm từ 15 xuống 5 phút
        duration_factor = 0.5
    elif minutes_watched >= 2:  # Thêm ngưỡng mới: 2 phút
        duration_factor = 0.3
    elif minutes_watched >= 1:  # Thêm ngưỡng mới: 1 phút
        duration_factor = 0.1
    else:  # Dưới 1 phút
        duration_factor = 0.0

    # 3. Yếu tố hoàn thành phim - GIẢM NGƯỠNG
    completion_factor = 0.7 if progress >= 50 else 0.0  # Giảm từ 90% xuống 50%

    # 4. Yếu tố thời lượng phim (phim ngắn/dài)
    movie_length_factor = 0.0
    movie_minutes = total_duration / 60
    if movie_minutes > 120:
        movie_length_factor = 0.3
    elif movie_minutes > 90:
        movie_length_factor = 0.2
    elif movie_minutes > 60:
        movie_length_factor = 0.1

    # 5. Bonus cho người dùng mới xem nhiều phim
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT COUNT(*) as watch_count FROM watch_history WHERE userId = %s", (user_id,))
        watch_count = cursor.fetchone()['watch_count'] or 0

        # Bonus cho người dùng mới có ít hơn 10 lần xem
        new_user_bonus = max(0, (10 - watch_count) * 0.1) if watch_count < 10 else 0.0
    except:
        new_user_bonus = 0.0
    finally:
        cursor.close()
        conn.close()

    # 6. Yếu tố ngẫu nhiên nhỏ
    import random
    random_factor = random.uniform(-0.1, 0.1)  # Giảm biên độ ngẫu nhiên

    # Tổng hợp tất cả yếu tố
    total_rating = (base_rating + progress_factor + duration_factor +
                    completion_factor + movie_length_factor + new_user_bonus + random_factor)

    # Đảm bảo rating trong khoảng 1.0 - 5.0
    final_rating = max(1.0, min(5.0, round(total_rating, 2)))

    print(f"🎯 Rating breakdown - User: {user_id}, Progress: {progress}%, "
          f"Minutes: {minutes_watched:.1f}, Base: {base_rating}, ProgressF: {progress_factor:.2f}, "
          f"DurationF: {duration_factor:.2f}, CompletionF: {completion_factor:.2f}, "
          f"NewUserBonus: {new_user_bonus:.2f}, Final: {final_rating}")

    return final_rating

# Route cho chatbot
@app.route('/api/chat', methods=['POST'])
def chat_with_bot():
    try:
        user_message = request.json.get('message')

        # Gửi message đến Rasa server
        rasa_response = requests.post(
            'http://localhost:5005/webhooks/rest/webhook',
            json={
                "sender": "user",
                "message": user_message
            }
        )

        if rasa_response.status_code == 200:
            responses = rasa_response.json()
            bot_messages = [resp.get('text', '') for resp in responses]
            return jsonify({
                "success": True,
                "messages": bot_messages
            })
        else:
            return jsonify({
                "success": False,
                "error": "Rasa server không phản hồi"
            })

    except Exception as e:
        print(f"Lỗi chatbot: {e}")
        return jsonify({
            "success": False,
            "error": "Lỗi kết nối chatbot"
        })


# Health check cho Rasa
@app.route('/api/chat/health', methods=['GET'])
def chat_health():
    try:
        response = requests.get('http://localhost:5005/')
        return jsonify({"status": "connected" if response.status_code == 200 else "disconnected"})
    except:
        return jsonify({"status": "disconnected"})


# Cache kết quả tìm kiếm semantic để tăng tốc độ
@lru_cache(maxsize=100)
def get_semantic_similar_movies_cached(movie_id, top_n=5):
    """
    Tìm phim tương tự theo nội dung với caching
    """
    try:
        # Lấy thông tin phim hiện tại
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
                       SELECT movieId, title, overview, genres
                       FROM movies
                       WHERE movieId = %s
                       """, (movie_id,))
        current_movie = cursor.fetchone()

        if not current_movie or not current_movie.get('overview'):
            return []

        # Tạo query từ title và overview
        query_text = f"{current_movie['title']} {current_movie['overview']}"

        # Tìm kiếm semantic với giới hạn nghiêm ngặt
        semantic_results = get_fast_semantic_similar_movies(
            query_text,
            current_movie['genres'],
            top_n * 3,  # Lấy nhiều hơn để filter và loại bỏ phim hiện tại
            current_movie_id=movie_id  # ✅ Truyền ID phim hiện tại để loại bỏ
        )

        cursor.close()
        conn.close()
        return semantic_results[:top_n]

    except Exception as e:
        print(f"❌ Lỗi semantic cached: {e}")
        return []

def fetch_posters_batch(movies_data):
    """
    Fetch poster cho nhiều phim cùng lúc - TỐI ƯU HIỆU SUẤT
    """
    posters = {}

    # Chia thành các batch nhỏ để tránh quá tải
    batch_size = 5
    for i in range(0, len(movies_data), batch_size):
        batch = movies_data[i:i + batch_size]

        # Tạo threads để fetch song song
        threads = []
        results = {}

        for item in batch:
            movie_id = item["movie_id"]
            row = item["row"]
            title = row["title"]

            # Kiểm tra cache trước
            cache_key = f"{movie_id}_{title}"
            if cache_key in poster_cache:
                posters[movie_id] = poster_cache[cache_key]
                continue

            # Tạo thread để fetch poster
            thread = threading.Thread(
                target=lambda m_id=movie_id, t=title, r=row, res=results:
                fetch_single_poster(m_id, t, r, res),
                daemon=True
            )
            threads.append(thread)
            thread.start()

        # Đợi tất cả threads hoàn thành
        for thread in threads:
            thread.join(timeout=3)  # Timeout 3 giây

        # Cập nhật kết quả
        posters.update(results)

    return posters


def fetch_single_poster(movie_id, title, row, results_dict):
    """
    Fetch poster cho một phim
    """
    try:
        current_poster = row.get("poster_update") or row.get("poster_url")
        cache_key = f"{movie_id}_{title}"

        # 1. Kiểm tra cache
        if cache_key in poster_cache:
            results_dict[movie_id] = poster_cache[cache_key]
            return

        # 2. Kiểm tra current_poster
        if current_poster and is_valid_url(current_poster):
            poster_cache[cache_key] = current_poster
            results_dict[movie_id] = current_poster
            return

        # 3. Fetch từ TMDb
        tmdb_info = fetch_tmdb_info(title)
        new_poster = tmdb_info.get("poster")

        if new_poster and is_valid_url(new_poster):
            # Cập nhật cache
            poster_cache[cache_key] = new_poster

            # Cập nhật database (background)
            update_poster_in_db(movie_id, new_poster)

            results_dict[movie_id] = new_poster
        else:
            # Dùng placeholder
            poster_cache[cache_key] = PLACEHOLDER
            results_dict[movie_id] = PLACEHOLDER

    except Exception as e:
        print(f"⚠️ Error fetching poster for '{title}': {e}")
        results_dict[movie_id] = PLACEHOLDER

def get_fast_semantic_similar_movies(query_text, genres, top_n=15, current_movie_id=None):
    """
    Phiên bản tối ưu của semantic search - ĐỒNG BỘ POSTER FETCHING
    """
    global movie_vectors, movie_rows, corpus_emb

    if movie_vectors is None or len(movie_rows) == 0:
        return []

    try:
        start_time = time.time()

        # Tối ưu: chỉ encode nếu cần
        query_emb = model.encode(query_text, convert_to_tensor=True)

        # Tính similarity
        cos_scores = util.cos_sim(query_emb, corpus_emb)[0]

        # Lấy top kết quả
        top_results = torch.topk(cos_scores, k=min(top_n * 2, len(movie_rows)))

        results = []
        added_ids = set()

        # 🔥 ĐỒNG BỘ: Tạo danh sách cần fetch poster trước
        movies_to_fetch = []

        for idx, score in zip(top_results.indices, top_results.values):
            if len(results) >= top_n:
                break

            row = movie_rows[int(idx)]
            movie_id = row["movieId"]

            # ✅ Bỏ qua phim hiện tại
            if current_movie_id and movie_id == current_movie_id:
                continue

            # Bỏ qua phim đã thêm
            if movie_id in added_ids:
                continue

            # Lọc theo similarity score
            if float(score) < 0.3:
                continue

            movies_to_fetch.append({
                "row": row,
                "score": float(score),
                "movie_id": movie_id
            })
            added_ids.add(movie_id)

        # 🔥 ĐỒNG BỘ: Fetch poster cho tất cả phim một lần
        posters = fetch_posters_batch(movies_to_fetch)

        # Tạo kết quả với poster đã fetch
        for item in movies_to_fetch:
            row = item["row"]
            movie_id = item["movie_id"]
            score = item["score"]

            poster_url = posters.get(movie_id, PLACEHOLDER)

            results.append({
                "movieId": movie_id,
                "title": row["title"],
                "genres": row.get("genres", ""),
                "poster": poster_url,
                "poster_path": poster_url,
                "poster_url": poster_url,
                "vote_average": row.get("vote_average", 0),
                "similarity_score": score
            })

        print(f"✅ Semantic search took: {time.time() - start_time:.2f}s - Found {len(results)} movies")
        return results

    except Exception as e:
        print(f"❌ Lỗi fast semantic similarity: {e}")
        return []


def ensure_poster_sync(movie_id, title, current_poster):
    """
    Đảm bảo có poster - PHIÊN BẢN ĐỒNG BỘ cho similar movies
    """
    cache_key = f"{movie_id}_{title}"

    # 1. Kiểm tra cache
    if cache_key in poster_cache:
        cached = poster_cache[cache_key]
        if is_valid_url(cached):
            return cached

    # 2. Kiểm tra current_poster
    if current_poster and is_valid_url(current_poster):
        poster_cache[cache_key] = current_poster
        return current_poster

    # 3. Fetch từ TMDb ngay lập tức (không background)
    try:
        tmdb_info = fetch_tmdb_info(title)
        new_poster = tmdb_info.get("poster")

        if new_poster and is_valid_url(new_poster):
            poster_cache[cache_key] = new_poster

            # Cập nhật DB trong background
            threading.Thread(
                target=update_poster_in_db,
                args=(movie_id, new_poster),
                daemon=True
            ).start()

            return new_poster
    except Exception as e:
        print(f"⚠️ Sync poster fetch error for '{title}': {e}")

    # 4. Trả về placeholder
    return PLACEHOLDER

def get_similar_movies(movie_id, top_n=5):
    """
    Lấy danh sách phim tương tự - ƯU TIÊN THEO NỘI DUNG
    """
    try:
        print(f"🔍 Tìm phim tương tự cho movieId: {movie_id}")

        # ƯU TIÊN 1: Tìm theo nội dung (semantic) với caching
        semantic_results = get_semantic_similar_movies_cached(movie_id, top_n)

        # ✅ Lọc lại để đảm bảo không có phim hiện tại
        semantic_results = [movie for movie in semantic_results if movie['movieId'] != movie_id]

        print(f"✅ Semantic results: {len(semantic_results)} phim")

        # Nếu có đủ kết quả semantic, trả về luôn
        if len(semantic_results) >= top_n:
            return semantic_results[:top_n]

        # ƯU TIÊN 2: Bổ sung bằng thể loại nếu cần
        if len(semantic_results) < top_n:
            needed = top_n - len(semantic_results)
            genre_based = get_genre_based_similar_movies(movie_id, needed)

            # ✅ Lọc lại để đảm bảo không có phim hiện tại
            genre_based = [movie for movie in genre_based if movie['movieId'] != movie_id]

            # Kết hợp và loại bỏ trùng lặp
            semantic_ids = {m['movieId'] for m in semantic_results}
            for movie in genre_based:
                if movie['movieId'] not in semantic_ids:
                    semantic_results.append(movie)

                if len(semantic_results) >= top_n:
                    break

        # ✅ Đảm bảo không vượt quá 5 phim
        final_results = semantic_results[:top_n]
        print(f"🎯 Final results: {len(final_results)} phim tương tự")

        return final_results

    except Exception as e:
        print(f"❌ Lỗi trong get_similar_movies: {e}")
        return get_fallback_similar_movies(movie_id, top_n)

def get_genre_based_similar_movies(movie_id, top_n=3):
    """
    Tìm phim theo thể loại - DÙNG ĐỒNG BỘ POSTER
    """
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Lấy thể loại của phim hiện tại
        cursor.execute("SELECT genres FROM movies WHERE movieId = %s", (movie_id,))
        current_movie = cursor.fetchone()

        if not current_movie or not current_movie['genres']:
            cursor.close()
            conn.close()
            return []

        current_genres = current_movie['genres']
        genre_terms = [genre.strip().lower() for genre in current_genres.split('|') if genre.strip()]

        if not genre_terms:
            cursor.close()
            conn.close()
            return []

        # Tìm phim cùng thể loại
        genre_conditions = " OR ".join(["LOWER(genres) LIKE %s" for _ in genre_terms])
        genre_params = [f"%{genre}%" for genre in genre_terms]

        query = f"""
            SELECT movieId, title, genres, 
                   COALESCE(poster_update, poster_url) as poster_url,
                   vote_average
            FROM movies
            WHERE movieId != %s AND ({genre_conditions})
            ORDER BY vote_average DESC
            LIMIT %s
        """

        cursor.execute(query, [movie_id] + genre_params + [top_n * 2])
        movies = cursor.fetchall()

        results = []
        for movie in movies:
            movie_id_val = movie["movieId"]
            title = movie["title"]
            current_poster = movie.get("poster_url")

            # 🔥 Dùng đồng bộ để đảm bảo có poster
            final_poster = ensure_poster_sync(movie_id_val, title, current_poster)

            results.append({
                "movieId": movie_id_val,
                "title": title,
                "genres": movie.get("genres", ""),
                "poster": final_poster,
                "poster_path": final_poster,
                "poster_url": final_poster,
                "vote_average": movie.get("vote_average", 0),
                "similarity_type": "genre_based"
            })

            if len(results) >= top_n:
                break

        cursor.close()
        conn.close()
        return results

    except Exception as e:
        print(f"❌ Lỗi genre-based: {e}")
        return []


def pre_fetch_posters_for_similar_movies(movie_id):
    """
    Pre-fetch posters cho các phim tương tự có thể xuất hiện
    """
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Lấy danh sách phim tương tự tiềm năng
        cursor.execute("""
            SELECT genres FROM movies WHERE movieId = %s
        """, (movie_id,))

        current_movie = cursor.fetchone()
        if not current_movie:
            return

        current_genres = current_movie['genres'] or ''

        # Tìm các phim cùng thể loại
        if current_genres:
            first_genre = current_genres.split('|')[0].strip() if '|' in current_genres else current_genres.strip()

            cursor.execute("""
                SELECT movieId, title, COALESCE(poster_update, poster_url) as poster_url
                FROM movies
                WHERE movieId != %s AND genres LIKE %s
                LIMIT 10
            """, (movie_id, f"%{first_genre}%"))

            potential_movies = cursor.fetchall()

            # Pre-fetch posters trong background
            for movie in potential_movies:
                movie_id_val = movie["movieId"]
                title = movie["title"]
                current_poster = movie.get("poster_url")

                # Kiểm tra cache trước
                cache_key = f"{movie_id_val}_{title}"
                if cache_key not in poster_cache:
                    threading.Thread(
                        target=ensure_poster_sync,
                        args=(movie_id_val, title, current_poster),
                        daemon=True
                    ).start()

        cursor.close()
        conn.close()

    except Exception as e:
        print(f"⚠️ Error pre-fetching posters: {e}")

def get_fallback_similar_movies(movie_id, top_n=5):
    """
    Fallback: phim phổ biến nếu các phương pháp khác fail - LOẠI BỎ PHIM HIỆN TẠI
    """
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
                       SELECT movieId, title, genres, poster_url, poster_update, vote_average
                       FROM movies
                       WHERE movieId != %s
                       ORDER BY popularity DESC, vote_average DESC
                           LIMIT %s
                       """, (movie_id, top_n * 2))  # Lấy nhiều hơn để filter

        movies = cursor.fetchall()
        results = []

        for movie in movies:
            # ✅ Đảm bảo không phải phim hiện tại
            if movie["movieId"] == movie_id:
                continue

            movie_id_val = movie["movieId"]
            title = movie["title"]
            current_poster = movie.get("poster_update") or movie.get("poster_url")
            final_poster = ensure_poster(movie_id_val, title, current_poster)

            results.append({
                "movieId": movie_id_val,
                "title": title,
                "genres": movie.get("genres", ""),
                "poster": final_poster,
                "vote_average": movie.get("vote_average", 0),
                "similarity_type": "popular_fallback"
            })

            if len(results) >= top_n:
                break

        cursor.close()
        conn.close()
        return results

    except Exception as e:
        print(f"❌ Lỗi fallback: {e}")
        return []

@app.route('/api/similar_movies/<int:movie_id>')
def get_similar_movies_api(movie_id):
    """API trả về danh sách phim tương tự - ĐẢM BẢO CÓ POSTER"""
    try:
        start_time = time.time()

        # 🔥 Pre-fetch posters trước khi lấy kết quả
        pre_fetch_posters_for_similar_movies(movie_id)

        # Lấy danh sách phim tương tự
        similar_movies = get_similar_movies(movie_id, top_n=5)

        # 🔥 ĐẢM BẢO tất cả phim đều có poster hợp lệ
        for movie in similar_movies:
            if not movie.get('poster') or not is_valid_url(movie['poster']):
                movie_id_val = movie['movieId']
                title = movie['title']
                current_poster = movie.get('poster')

                # Fetch poster đồng bộ nếu thiếu
                final_poster = ensure_poster_sync(movie_id_val, title, current_poster)

                # Cập nhật lại kết quả
                movie['poster'] = final_poster
                movie['poster_path'] = final_poster
                movie['poster_url'] = final_poster

        processing_time = time.time() - start_time
        print(f"✅ Similar movies API took: {processing_time:.2f}s - Returned {len(similar_movies)} movies")

        return jsonify({
            "success": True,
            "similar_movies": similar_movies,
            "processing_time": f"{processing_time:.2f}s",
            "count": len(similar_movies),
            "all_have_posters": all('poster' in m and is_valid_url(m['poster']) for m in similar_movies)
        })

    except Exception as e:
        print(f"❌ Lỗi API similar_movies: {e}")
        return jsonify({
            "success": False,
            "similar_movies": [],
            "error": str(e)
        }), 500

@app.route('/')
def index():
    is_logged_in = "user_id" in session
    return render_template("index.html", is_logged_in=is_logged_in)

if __name__ == '__main__':
    app.run(debug=True)








