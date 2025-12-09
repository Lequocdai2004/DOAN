import pandas as pd
import re, os, joblib, logging, ast, requests, traceback
import mysql.connector
import unicodedata
from mysql.connector.errors import IntegrityError
from werkzeug.security import generate_password_hash,check_password_hash
from flask import Flask, request, jsonify, render_template, session, url_for, redirect
from flask_session import Session
from surprise import SVD, Dataset, Reader, KNNBasic
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.cluster import MiniBatchKMeans
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy import create_engine,text
from datetime import datetime
import random, smtplib, ssl, time
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.utils import formataddr
from datetime import date
from werkzeug.utils import secure_filename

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

engine = create_engine("mysql+pymysql://lequocdai:@localhost/movie_db?charset=utf8mb4")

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
        return jsonify({"success": False, "message": "Username phải dài hơn 4 ký tự."})

    # Kiểm tra độ dài mật khẩu
    if len(password) <= 4:
        return jsonify({"success": False, "message": "Mật khẩu phải dài hơn 4 ký tự."})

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

        # Tạo hash và lưu vào DB
        hashed_password = generate_password_hash(password)
        cursor.execute("INSERT INTO users (username, password, email) VALUES (%s, %s, %s)",
                       (username, hashed_password, email))
        conn.commit()

        # 🔔 Lấy user_id mới và ghi thông báo
        new_user_id = cursor.lastrowid
        add_notification_for_new_user(new_user_id, username)

        return jsonify({"success": True, "message": "✅ Registration Successful!"})

    except IntegrityError as e:
        print("❌ Lỗi CSDL:", e)
        return jsonify({"success": False, "message": "🚨 Lỗi hệ thống. Vui lòng thử lại!"})

    finally:
        cursor.close()
        conn.close()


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
    data = request.json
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

    # Tạo mã xác nhận và thời gian
    code = str(random.randint(100000, 999999))
    session['reset_code'] = code
    session['reset_email'] = email
    session['reset_code_time'] = int(time.time())  # Thời gian tính bằng giây

    # Gửi email
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = "Mã xác nhận đặt lại mật khẩu"
        msg["From"] = formataddr(("Movie System", EMAIL_SENDER))
        msg["To"] = email

        html = f"""
        <html><body>
        <h1>Movie System</h1>
        <p>Xin chào bạn! Mã xác nhận đặt lại mật khẩu của bạn là:</p>
        <h2>{code}</h2>
        <p>Mã này có hiệu lực trong 5 phút.</p>
        </body></html>
        """

        part = MIMEText(html, "html")
        msg.attach(part)

        # ✅ Dùng TLS với starttls() thay vì SSL
        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
            server.starttls(context=ssl.create_default_context())
            server.login(EMAIL_SENDER, EMAIL_PASSWORD)
            server.sendmail(EMAIL_SENDER, email, msg.as_string())

        return jsonify({"success": True, "message": "✅ Đã gửi mã xác nhận đến email."})


    except Exception as e:
        print("Lỗi gửi email:", e)
        return jsonify({"success": False, "message": "Lỗi khi gửi email."})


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
    username = session.get("username")
    role = session.get("role")

    if not user_id:
        return jsonify({"success": False, "message": "Bạn chưa đăng nhập!"})

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Ghi log trước khi xoá session
        if role == "admin":
            log_activity(user_id, username, "❌ Đã xoá tài khoản (admin)")
        else:
            log_activity(user_id, username, "❌ Đã xoá tài khoản (user)")

        cursor.execute("DELETE FROM users WHERE userId = %s", (user_id,))
        conn.commit()

        cursor.close()
        conn.close()

        # Xóa session sau khi ghi log
        session.clear()

        return jsonify({"success": True, "message": "✅ Tài khoản đã được xoá và đăng xuất thành công!"})

    except Exception as e:
        print("❌ Lỗi khi xoá tài khoản:", e)
        return jsonify({"success": False, "message": "Lỗi hệ thống khi xoá tài khoản."})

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

def get_movie_details(title):
    """Gọi TMDb API để lấy poster và genres theo tên phim"""
    try:
        search_url = f"{TMDB_BASE_URL}/search/movie?api_key={TMDB_API_KEY}&query={title}"
        search_response = requests.get(search_url).json()

        results = search_response.get("results")
        if results and len(results) > 0:
            movie = results[0]  # <- Cẩn thận ở đây
            poster_path = movie.get("poster_path")
            poster_url = f"https://image.tmdb.org/t/p/w500{poster_path}" if poster_path else None

            movie_id = movie.get("id")
            genres = ""

            if movie_id:
                detail_url = f"{TMDB_BASE_URL}/movie/{movie_id}?api_key={TMDB_API_KEY}&language=en-US"
                detail_response = requests.get(detail_url).json()
                genres = ", ".join([g["name"] for g in detail_response.get("genres", [])])

            return {
                "poster": poster_url or "https://via.placeholder.com/200x280?text=No+Image",
                "genres": genres
            }

    except Exception as e:
        print(f"Lỗi khi gọi TMDb API cho '{title}':", e)

    return {
        "poster": "https://via.placeholder.com/200x280?text=No+Image",
        "genres": ""
    }

@app.route('/movie_details/<int:movie_id>', methods=['GET'])
def movie_details(movie_id):
    """API lấy thông tin chi tiết phim từ MySQL và tăng lượt xem"""
    try:
        print(f"🔍 Nhận request cho movieId = {movie_id}")

        query = f"""
        SELECT title, genres, overview, release_date, runtime, vote_average, vote_count, poster, poster_update, tmdbId, video_url
        FROM movies
        WHERE movieId = {movie_id}
        """
        movie_info = pd.read_sql(query, engine)
        movie = movie_info.iloc[0]

        # Ưu tiên dùng poster_update nếu có
        poster_url = movie.get("poster_update") or movie.get("poster")
        if not poster_url:
            tmdb_info = get_movie_details(movie["title"])
            poster_url = tmdb_info.get("poster", "https://via.placeholder.com/150")

        response_data = {
            "movieId": movie_id,
            "title": movie["title"],
            "genres": movie["genres"] if pd.notna(movie["genres"]) else "Không có thông tin",
            "description": movie["overview"] if pd.notna(movie["overview"]) else "Không có mô tả",
            "release_date": str(movie["release_date"]) if pd.notna(movie["release_date"]) else "Không rõ",
            "runtime": int(movie["runtime"]) if pd.notna(movie["runtime"]) else 0,
            "vote_average": float(movie["vote_average"]) if pd.notna(movie["vote_average"]) else 0.0,
            "vote_count": int(movie["vote_count"]) if pd.notna(movie["vote_count"]) else 0,
            "poster": poster_url,
            "video_url": movie.get("video_url") or "/static/movies/Minions_2015.mp4"
        }

        print(f"✅ API Response: {response_data}")
        return jsonify(response_data)

    except Exception as e:
        print(f"❌ Lỗi API movie_details: {e}")
        return jsonify({"error": f"Lỗi server! Chi tiết: {str(e)}"}), 500


@app.route('/movie_details_by_tmdb/<int:tmdb_id>', methods=['GET'])
def movie_details_by_tmdb(tmdb_id):
    """API lấy thông tin chi tiết phim từ TMDb API theo tmdbId và trả thêm movieId nội bộ nếu có"""
    try:
        print(f"🔍 Nhận request cho tmdbId = {tmdb_id}")

        # Gọi TMDb API để lấy thông tin phim
        url = f"https://api.themoviedb.org/3/movie/{tmdb_id}?api_key={TMDB_API_KEY}&language=en-US"
        response = requests.get(url)
        data = response.json()

        if response.status_code != 200:
            print("⚠️ Không tìm thấy phim trên TMDb!")
            return jsonify({"error": "Không tìm thấy phim trên TMDb!"}), 404

        # 🔍 Tìm movieId nội bộ tương ứng với tmdbId (trong CSDL)
        with engine.connect() as conn:
            result = conn.execute(
                text("SELECT movieId FROM movies WHERE tmdbId = :tmdb_id OR movieId = :tmdb_id"),
                {"tmdb_id": tmdb_id}
            ).fetchone()
            # 🎯 Nếu không có thì fallback = tmdbId (giả định)
            movie_id = result[0] if result else tmdb_id

        # 📦 Chuẩn bị dữ liệu trả về
        movie_details = {
            "movieId": movie_id,  # ✅ Quan trọng để hiển thị bình luận
            "tmdbId": tmdb_id,
            "title": data.get("title", "Không rõ"),
            "genres": ", ".join([g["name"] for g in data.get("genres", [])]) if data.get("genres") else "Không có thông tin",
            "description": data.get("overview", "Không có mô tả"),
            "release_date": data.get("release_date", "Không rõ"),
            "runtime": data.get("runtime") if data.get("runtime") is not None else 0,
            "vote_average": data.get("vote_average") if data.get("vote_average") is not None else 0.0,
            "vote_count": data.get("vote_count") if data.get("vote_count") is not None else 0,
            "poster": f"https://image.tmdb.org/t/p/w500{data.get('poster_path')}" if data.get('poster_path') else "https://via.placeholder.com/150",
            "video_url": "/static/movies/Minions_2015.mp4"
        }

        print(f"✅ API Response: {movie_details}")
        return jsonify(movie_details)

    except Exception as e:
        print(f"❌ Lỗi API movie_details_by_tmdb: {e}")
        return jsonify({"error": f"Lỗi server! Chi tiết: {str(e)}"}), 500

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


ratings = pd.read_csv("C:/Users/lequo/Downloads/ratings.csv", usecols=['userId', 'movieId', 'rating'])
movies = pd.read_csv("C:/Users/lequo/Downloads/movies_metadata.csv", usecols=['id', 'title','genres','overview'], low_memory=False)
movies['id'] = pd.to_numeric(movies['id'], errors='coerce')
movies.dropna(subset=['id'], inplace=True)
movies['id'] = movies['id'].astype(int)

links = pd.read_csv("C:/Users/lequo/Downloads/links.csv", usecols=['movieId', 'tmdbId'])
ratings = ratings.merge(links, on='movieId', how='left').dropna(subset=['tmdbId'])
ratings['tmdbId'] = ratings['tmdbId'].astype(int)

movies.columns = movies.columns.str.strip()

engine = create_engine("mysql+pymysql://lequocdai:@localhost/movies_recommendation")

movies['overview'] = movies['overview'].fillna('')
movies['title'] = movies['title'].fillna('')
movies['genres'] = movies['genres'].fillna('[]').apply(
    lambda x: ' '.join([g['name'] for g in ast.literal_eval(x) if isinstance(g, dict)]) if x.strip() else ''
)

movies['combined_features'] = movies['title'] + " " + movies['genres'] + " " + movies['overview']
movies = movies[movies['combined_features'].str.strip() != '']

logging.info(f"Number of movies after preprocessing: {movies.shape[0]}")

movies = movies.reset_index(drop=True)

tfidf = TfidfVectorizer(stop_words='english')
tfidf_matrix = tfidf.fit_transform(movies['combined_features'])

logging.info(f"TF-IDF Matrix shape: {tfidf_matrix.shape}")

kmeans = MiniBatchKMeans(n_clusters=8, random_state=42)
kmeans.fit(tfidf_matrix)
movies['cluster'] = kmeans.labels_

def search_similar_movies(query, tfidf_matrix, tfidf, movies_df, top_n=10):
    query_vec = tfidf.transform([query])
    if query_vec.nnz == 0:
        logging.warning("Query vector is empty, returning no results.")
        return []

    cluster_id = kmeans.predict(query_vec)[0]
    cluster_movies = movies_df[movies_df['cluster'] == cluster_id]

    if cluster_movies.empty:
        logging.warning("No movies found in the same cluster as the query.")
        return []

    cluster_tfidf_matrix = tfidf_matrix[cluster_movies.index]

    cosine_similarities = cosine_similarity(query_vec, cluster_tfidf_matrix).flatten()
    similar_indices = cosine_similarities.argsort()[-top_n:][::-1]

    search_results = [{
        'title': cluster_movies.iloc[i]['title'],
        'overview': cluster_movies.iloc[i]['overview'],
        'similarity_score': f"{cosine_similarities[i]:.2f}"
    } for i in similar_indices if cosine_similarities[i] > 0]

    return search_results

@app.route('/search_movies', methods=['POST'])
def search_movies_combined():
    try:
        query = request.form.get('query', '').strip()
        if not query:
            return jsonify({'error': 'Query cannot be empty.'}), 400

        results = []
        titles_added = set()

        conn = get_db_connection()
        cursor = conn.cursor()

        title_matches = movies[movies['title'].str.lower().str.contains(query.lower(), na=False)]

        if not title_matches.empty:
            for _, row in title_matches.head(5).iterrows():
                movie_title = row['title']
                movie_overview = row['overview']
                movie_id = row.get('id')

                titles_added.add(movie_title.lower())

                details = get_movie_details(movie_title)
                poster_url = None
                genres_str = ""

                if movie_id:
                    cursor.execute("SELECT poster_update, poster FROM movies WHERE movieId = %s", (movie_id,))
                    row_check = cursor.fetchone()
                    if row_check:
                        poster_update, poster = row_check
                        poster_url = poster_update or poster  # ✅ Ưu tiên poster_update
                        genres_str = movies.loc[movies['id'] == movie_id, 'genres'].values[
                            0] if not movies.empty else ""

                # Nếu DB không có poster thì gọi TMDb
                if not poster_url:
                    details = get_movie_details(movie_title)
                    poster_url = details.get('poster', 'https://via.placeholder.com/150')
                    genres_str = details.get('genres', '')

                results.append({
                    'movieId': movie_id,
                    'title': movie_title,
                    'overview': movie_overview,
                    'similarity_score': '1.00',
                    'poster_path': poster_url,
                    'genres': genres_str
                })

        search_results = search_similar_movies(query, tfidf_matrix, tfidf, movies)

        for result in search_results:
            title = result['title']
            if title.lower() in titles_added:
                continue

            movie_id = next((m['id'] for _, m in movies.iterrows() if m['title'] == title), None)
            details = get_movie_details(title)
            poster_url = details.get('poster', 'https://via.placeholder.com/150')
            genres_str = details.get('genres', '')

            # ✅ Cập nhật poster_url nếu chưa có
            if movie_id:
                cursor.execute("SELECT poster_url FROM movies WHERE movieId = %s", (movie_id,))
                row_check = cursor.fetchone()

                if row_check and (row_check[0] is None or row_check[0] == ''):
                    cursor.execute("UPDATE movies SET poster_url = %s WHERE movieId = %s", (poster_url, movie_id))
                    conn.commit()

            results.append({
                'movieId': movie_id,
                'title': title,
                'overview': result['overview'],
                'similarity_score': result['similarity_score'],
                'poster_path': poster_url,
                'genres': genres_str
            })

        cursor.close()
        conn.close()

        if not results:
            return jsonify({'results': [], 'message': 'No movies found.'})

        return jsonify({'results': results[:10]})

    except Exception as e:
        logging.exception("🔥 Error in /search_movies:")
        return jsonify({'error': f'Server error: {str(e)}'}), 500

@app.route('/autocomplete', methods=['GET'])
def autocomplete():
    query = request.args.get('q', '').strip().lower()
    if not query:
        return jsonify([])

    matched_titles = movies[movies['title'].str.lower().str.contains(query, na=False)]
    suggestions = matched_titles['title'].drop_duplicates().head(5).tolist()
    return jsonify(suggestions)

@app.route('/search_by_genre', methods=['POST'])
def search_by_genre():
    genre = request.form.get('genre', '').strip()
    if not genre:
        return jsonify({'results': []})

    filtered_movies = movies[movies['genres'].str.contains(genre, case=False, na=False)]

    results = []
    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        for _, movie_row in filtered_movies.head(10).iterrows():
            movie_id = int(movie_row['id'])
            movie_title = movie_row['title']
            movie_overview = movie_row.get('overview', '')

            # Lấy thông tin chi tiết từ API hoặc cache
            details = get_movie_details(movie_title)
            poster_url = details.get('poster', 'https://via.placeholder.com/180')
            genres_str = details.get('genres', '')

            # Lưu poster_url vào DB nếu chưa có
            cursor.execute("SELECT poster_url FROM movies WHERE movieId = %s", (movie_id,))
            row = cursor.fetchone()

            if row and (row[0] is None or row[0] == ''):
                cursor.execute("UPDATE movies SET poster_url = %s WHERE movieId = %s", (poster_url, movie_id))
                conn.commit()

            results.append({
                'movieId': movie_id,
                'title': movie_title,
                'overview': movie_overview,
                'poster_path': poster_url,
                'genres': genres_str
            })

        return jsonify({'results': results})

    except Exception as e:
        logging.exception("🔥 Error in /search_by_genre:")
        return jsonify({'error': f'Server error: {str(e)}'}), 500

    finally:
        cursor.close()
        conn.close()


def get_rating_count(conn):
    count_query = "SELECT COUNT(*) as count FROM ratings"
    return pd.read_sql(count_query, engine).iloc[0]["count"]

def load_last_training_count():
    if not os.path.exists(COUNT_PATH):
        return 0
    with open(COUNT_PATH, "r") as f:
        return int(f.read().strip())

def save_training_count(count):
    with open(COUNT_PATH, "w") as f:
        f.write(str(count))

def train_and_save_model(train_df):
    reader = Reader(rating_scale=(0.5, 5.0))
    # data = Dataset.load_from_df(train_df[['userId', 'tmdbId', 'rating']], reader)
    data = Dataset.load_from_df(train_df[['userId', 'movieId', 'rating']], reader)
    trainset = data.build_full_trainset()

    model = SVD(n_factors=50, n_epochs=30, lr_all=0.005, reg_all=0.05)
    model.fit(trainset)

    joblib.dump((model, trainset), MODEL_PATH)
    return model, trainset

def load_model():
    return joblib.load(MODEL_PATH)

def load_knn_training_count():
    if not os.path.exists(KNN_COUNT_PATH):
        return 0
    with open(KNN_COUNT_PATH, "r") as f:
        return int(f.read().strip())

def save_knn_training_count(count):
    with open(KNN_COUNT_PATH, "w") as f:
        f.write(str(count))

def train_and_save_knn(train_df):
    reader = Reader(rating_scale=(0.5, 5.0))
    data = Dataset.load_from_df(train_df[['userId', 'tmdbId', 'rating']], reader)
    trainset = data.build_full_trainset()

    sim_options = {
        "name": "cosine",
        "user_based": True
    }
    knn_model = KNNBasic(sim_options=sim_options)
    knn_model.fit(trainset)

    joblib.dump((knn_model, trainset), KNN_MODEL_PATH)
    return knn_model, trainset

def load_knn_model():
    return joblib.load(KNN_MODEL_PATH)


def round_rating(r):
    return round(min(5.0, max(0.5, r)) * 2) / 2

def recommend_movies(user_id, top_n=10):
    """Gợi ý phim:
    - User mới ➔ Dùng KNN (User-based)
    - User cũ ➔ Dùng SVD + KNN ensemble
    """
    conn = get_db_connection()
    if conn is None:
        return []

    try:
        query = """
        SELECT r.userId, r.movieId, r.rating, l.tmdbId
        FROM ratings r
        LEFT JOIN links l ON r.movieId = l.movieId;
        """
        new_ratings = pd.read_sql(query, engine)
        new_ratings['tmdbId'] = new_ratings['tmdbId'].fillna(new_ratings['movieId']).astype(int)
        new_ratings = new_ratings.groupby(["userId", "tmdbId"])['rating'].mean().reset_index()

        user_ratings = new_ratings[new_ratings['userId'] == user_id]
        num_rated = len(user_ratings)

        if num_rated < 3:
            print(f"🔄 User {user_id} là người mới (đánh giá {num_rated} phim). Dùng User-Based Filtering (KNNBasic).")

            if not os.path.exists(KNN_MODEL_PATH):
                print("🔁 Đang huấn luyện KNNBasic...")
                knn_model, knn_trainset = train_and_save_knn(new_ratings)
            else:
                knn_model, knn_trainset = load_knn_model()

            watched_movies_query = f"SELECT DISTINCT movieId FROM ratings WHERE userId = {user_id}"
            watched_movies = pd.read_sql(watched_movies_query, engine)
            watched_movie_ids = set(watched_movies["movieId"].dropna().astype(int))

            all_movie_ids_query = "SELECT DISTINCT movieId FROM movies"
            all_movie_ids = set(pd.read_sql(all_movie_ids_query, engine)["movieId"])

            unseen_movies = list(all_movie_ids - watched_movie_ids)

            predictions = []
            for movie_id in unseen_movies:
                try:
                    pred = knn_model.predict(user_id, movie_id).est
                    predictions.append((movie_id, pred))
                except:
                    continue

            top_movies = sorted(predictions, key=lambda x: x[1], reverse=True)[:top_n]

            movie_data_query = "SELECT movieId, title FROM movies"
            movie_data = pd.read_sql(movie_data_query, engine)

            result = pd.DataFrame(top_movies, columns=['tmdbId', 'predicted_rating'])
            result = result.merge(movie_data, left_on="tmdbId", right_on="movieId", how="left")[
                ['tmdbId', 'title', 'predicted_rating']]
            result["details"] = result["title"].apply(get_movie_details)

            print(f"📊 Predicting cho user {user_id} - số phim đã đánh giá: {num_rated}")
            print("🎬 Top phim được gợi ý:")
            print(result[["title", "predicted_rating"]])

            return result[['tmdbId', 'title', 'predicted_rating', 'details']].to_dict(orient='records')


        print(f"✅ User {user_id} là user cũ (đã đánh giá {num_rated} phim). Dùng SVD + KNN ensemble.")


        watched_movies_query = f"SELECT DISTINCT movieId FROM ratings WHERE userId = {user_id}"
        watched_movies = pd.read_sql(watched_movies_query, engine)

        watched_links_query = "SELECT movieId, tmdbId FROM links WHERE tmdbId IS NOT NULL"
        watched_links = pd.read_sql(watched_links_query, engine)

        watched_movies = watched_movies.merge(watched_links, on="movieId", how="left")
        watched_tmdb_ids = set(watched_movies["tmdbId"].dropna().astype(int))


        rated_movies_query = f"SELECT DISTINCT movieId FROM ratings WHERE userId = {user_id} AND rating IS NOT NULL"
        rated_movies = set(pd.read_sql(rated_movies_query, engine)["movieId"].dropna().astype(int))


        all_tmdb_ids_query = "SELECT DISTINCT tmdbId FROM links WHERE tmdbId IS NOT NULL"
        all_tmdb_ids = set(pd.read_sql(all_tmdb_ids_query, engine)["tmdbId"])
        unseen_movies = list(all_tmdb_ids - watched_tmdb_ids - rated_movies)

        if not unseen_movies:
            return []

        current_count = get_rating_count(engine)
        last_count = load_last_training_count()

        if not os.path.exists(MODEL_PATH) or current_count - last_count > RETRAIN_THRESHOLD:
            print("🔁 Đang huấn luyện lại mô hình SVD...")
            model, trainset = train_and_save_model(new_ratings)
            save_training_count(current_count)
        else:
            print("✅ Đang dùng mô hình đã lưu")
            model, trainset = load_model()



        if not os.path.exists(KNN_MODEL_PATH):
            print("🔁 Đang huấn luyện lại mô hình KNNBasic...")
            knn_model, knn_trainset = train_and_save_knn(new_ratings)
            save_knn_training_count(current_count)
        else:
            print("✅ Đang dùng mô hình KNNBasic đã lưu")
            knn_model, knn_trainset = load_knn_model()


        predictions = []
        for movie_id in unseen_movies:
            svd_pred = model.predict(user_id, movie_id).est
            knn_pred = knn_model.predict(user_id, movie_id).est
            final_score = 0.7 * svd_pred + 0.3 * knn_pred
            predictions.append((movie_id, final_score))

        top_movies = sorted(predictions, key=lambda x: x[1], reverse=True)[:top_n]


        movie_data_query = "SELECT movieId, title FROM movies"
        movie_data = pd.read_sql(movie_data_query, engine)

        result = pd.DataFrame(top_movies, columns=['tmdbId', 'predicted_rating'])
        result = result.merge(movie_data, left_on="tmdbId", right_on="movieId", how="left")[
            ['tmdbId', 'title', 'predicted_rating']]
        result = result[~result["tmdbId"].isin(watched_tmdb_ids)]
        result["details"] = result["title"].apply(get_movie_details)

        print(f"📊 Predicting cho user {user_id} - số phim đã đánh giá: {num_rated}")
        print("🎬 Top phim được gợi ý:")
        print(result[["title", "predicted_rating"]])

        return result[['tmdbId', 'title', 'predicted_rating', 'details']].to_dict(orient='records')

    except Exception as e:
        print(f"❌ Lỗi gợi ý phim: {e}")
        return []

    finally:
        conn.close()

@app.route('/recommend', methods=['GET'])
def recommend():
    if "user_id" not in session:
        return jsonify({"success": False, "message": "Chưa đăng nhập!"})

    if get_setting("recommendation_status") == 'off':
        return jsonify({"success": False, "message": "Hệ thống gợi ý đang bị tắt."})

    user_id = session["user_id"]
    recommended_movies = recommend_movies(user_id)

    if not recommended_movies:
        return jsonify({"success": False, "message": "Không có dữ liệu gợi ý!"})

    return jsonify({"success": True, "movies": recommended_movies})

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

    # Tổng số yêu thích (gộp cả 2 bảng)
    cursor.execute("SELECT (SELECT COUNT(*) FROM favorites) + (SELECT COUNT(*) FROM favorite_tmdb) AS total_favorites")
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

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Lấy thông tin user
        cursor.execute("SELECT username, role FROM users WHERE userId = %s", (user_id,))
        user_to_delete = cursor.fetchone()

        if not user_to_delete:
            return jsonify({"success": False, "message": "Người dùng không tồn tại!"}), 404

        # Không cho xoá admin hoặc chính mình
        if user_to_delete["role"] == "admin" or int(user_id) == session.get("user_id"):
            return jsonify({"success": False, "message": "❌ Không thể xoá admin hoặc chính mình!"}), 403

        # Xoá user
        cursor.execute("DELETE FROM users WHERE userId = %s", (user_id,))
        conn.commit()

        log_activity(session["user_id"], session["username"],
                     f"Đã xoá người dùng: {user_to_delete['username']} (ID: {user_id})")

        return jsonify({"success": True})

    except Exception as e:
        print("❌ Lỗi khi xoá user:", e)
        return jsonify({"success": False, "message": "Lỗi server!"}), 500
    finally:
        cursor.close()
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

    # Lấy favorites từ bảng `favorite_tmdb` (tmdbId)
    cursor.execute("""
        SELECT ft.userId, ft.tmdbId, ft.added_at,
               u.username AS user_name
        FROM favorite_tmdb ft
        JOIN users u ON ft.userId = u.userId
        ORDER BY ft.added_at DESC
        LIMIT 15
    """)
    favorites_tmdb = cursor.fetchall()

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
        favorites_tmdb=favorites_tmdb,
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
    movie_title = data.get("movie", "").strip().lower()
    rating = data.get("rating")
    comment = data.get("comment", "").strip()

    try:
        rating = float(rating)
        if rating < 0.5 or rating > 5.0:
            return jsonify({"success": False, "message": "⚠️ Rating phải trong khoảng 0.5 - 5.0!"})
    except ValueError:
        return jsonify({"success": False, "message": "⚠️ Rating không hợp lệ!"})

    conn = get_db_connection()
    cursor = conn.cursor(buffered=True)

    try:
        cursor.execute("SELECT movieId FROM movies WHERE LOWER(title) COLLATE utf8mb4_general_ci = %s", (movie_title,))
        movie = cursor.fetchone()

        if movie:
            movie_id = movie[0]

            cursor.execute("SELECT COUNT(*) FROM ratings WHERE userId = %s AND movieId = %s", (user_id, movie_id))
            already_rated = cursor.fetchone()[0]

            if already_rated > 0:
                return jsonify({"success": False, "message": f"⚠️ Bạn đã đánh giá phim '{movie_title}' trước đó! Hãy thử phim khác!"})

            cursor.execute(
                "INSERT INTO ratings (userId, movieId, rating, comment, timestamp) VALUES (%s, %s, %s, %s, NOW())",
                (user_id, movie_id, rating, comment if comment else None)  # Nếu không có comment, lưu NULL
            )
            conn.commit()

            print(f"✅ Đã lưu đánh giá: {movie_title} - {rating} sao (User {user_id}), Bình luận: {comment}")

            new_ratings = pd.read_sql("SELECT userId, movieId, rating FROM ratings", engine)
            print("📊 Dữ liệu đánh giá mới nhất:", new_ratings.tail(10))

            current_count = get_rating_count(conn)
            last_count = load_last_training_count()

            if current_count - last_count >= RETRAIN_THRESHOLD:
                print("🔁 Huấn luyện lại mô hình vì đã đủ số lượng đánh giá mới...")
                train_and_save_model(new_ratings)
                save_training_count(current_count)
            else:
                print("ℹ️ Chưa cần huấn luyện lại mô hình.")

            print("✅ Mô hình đã được cập nhật sau khi user đánh giá!")

            return jsonify({"success": True, "message": f"Đã đánh giá '{movie_title}' với {rating} sao với bình luận '{comment}'!", "comment": comment})

        return jsonify({"success": False, "message": f"⚠️ Phim '{movie_title}' không tồn tại trong hệ thống!"})

    except mysql.connector.Error as e:
        return jsonify({"success": False, "message": f"Lỗi database: {e}"})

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

            # Ưu tiên poster_update nếu có, nếu không thì dùng poster_url
            final_poster = poster_update.strip() if poster_update and poster_update.strip() else poster_url

            # Nếu vẫn chưa có poster => gọi API TMDB để bổ sung
            if not final_poster or final_poster.strip() == "":
                details = get_movie_details(title)
                final_poster = details.get("poster", "https://via.placeholder.com/200x280?text=No+Image")

                # Cập nhật poster_url vào DB (chỉ update poster_url gốc)
                try:
                    update_query = "UPDATE movies SET poster_url = %s WHERE movieId = %s"
                    cursor.execute(update_query, (final_poster, movie_id))
                    conn.commit()
                except Exception as e:
                    print(f"Lỗi khi cập nhật poster cho movieId {movie_id}: {e}")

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

@app.route('/favorites/check', methods=['POST'])
def check_favorite():
    user_id = session.get('user_id')
    data = request.get_json()
    movie_id = data.get('movieId')
    tmdb_id = data.get('tmdbId')

    if not user_id:
        return jsonify({'error': 'Thiếu user'}), 400

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    if movie_id:
        cursor.execute("SELECT 1 FROM favorites WHERE userId = %s AND movieId = %s", (user_id, movie_id))
    elif tmdb_id:
        cursor.execute("SELECT 1 FROM favorite_tmdb WHERE userId = %s AND tmdbId = %s", (user_id, tmdb_id))
    else:
        return jsonify({'error': 'Thiếu dữ liệu'}), 400

    result = cursor.fetchone()
    cursor.close()
    conn.close()

    return jsonify({'isFavorite': bool(result)})

@app.route('/favorites/add', methods=['POST'])
def add_favorite():
    user_id = session.get('user_id')
    data = request.get_json()
    movie_id = data.get('movieId')

    if not user_id:
        return jsonify({'error': 'Chưa đăng nhập'}), 401
    if not movie_id:
        return jsonify({'error': 'Thiếu dữ liệu'}), 400

    conn = get_db_connection()
    if conn is None:
        return jsonify({'error': 'DB error'}), 500

    cursor = conn.cursor()

    # ✅ Chèn nếu chưa có
    cursor.execute("""
        INSERT IGNORE INTO favorites (userId, movieId)
        VALUES (%s, %s)
    """, (user_id, movie_id))
    conn.commit()

    # ✅ Kiểm tra nếu chưa có poster_url thì mới cập nhật
    cursor.execute("SELECT poster_url, title FROM movies WHERE movieId = %s", (movie_id,))
    row = cursor.fetchone()

    if row:
        poster_url, title = row
        if not poster_url or poster_url.strip() == "":
            try:
                details = get_movie_details(title)
                new_poster_url = details.get("poster", "https://via.placeholder.com/150")

                cursor.execute("UPDATE movies SET poster_url = %s WHERE movieId = %s", (new_poster_url, movie_id))
                conn.commit()
            except Exception as e:
                print(f"⚠️ Không thể cập nhật poster_url cho movieId {movie_id}: {e}")

    cursor.close()
    conn.close()

    return jsonify({'status': 'added'})

@app.route('/favorites/remove', methods=['POST'])
def remove_favorite():
    user_id = session.get('user_id')
    data = request.get_json()
    movie_id = data.get('movieId')
    tmdb_id = data.get('tmdbId')

    if not user_id:
        return jsonify({'error': 'Chưa đăng nhập'}), 401

    conn = get_db_connection()
    cursor = conn.cursor()

    if movie_id:
        cursor.execute("""
            DELETE FROM favorites
            WHERE userId = %s AND movieId = %s
        """, (user_id, movie_id))
    elif tmdb_id:
        cursor.execute("""
            DELETE FROM favorite_tmdb
            WHERE userId = %s AND tmdbId = %s
        """, (user_id, tmdb_id))
    else:
        return jsonify({'error': 'Thiếu dữ liệu'}), 400

    conn.commit()
    cursor.close()
    conn.close()

    return jsonify({'status': 'removed'})

@app.route('/favorites')
def show_favorites_page():
    user_id = session.get('user_id')
    if not user_id:
        return redirect('/login')
    # Trả về template, JS sẽ gọi API để load dữ liệu
    return render_template('favorites.html')

@app.route('/api/favorites')
def get_favorites_api():
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({"error": "Not logged in"}), 401

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Lấy phim từ bảng favorites (movieId)
    cursor.execute("""
        SELECT m.movieId, m.title, m.genres, m.overview, m.release_date, m.vote_average,
               m.poster_url
        FROM favorites f
        JOIN movies m ON f.movieId = m.movieId
        WHERE f.userId = %s
    """, (user_id,))
    local_favorites = cursor.fetchall()

    # Lấy phim từ bảng favorite_tmdb (tmdbId)
    cursor.execute("""
        SELECT tmdbId FROM favorite_tmdb WHERE userId = %s
    """, (user_id,))
    tmdb_favs = cursor.fetchall()

    cursor.close()
    conn.close()

    all_favorites = []

    # Xử lý local favorites như cũ
    for movie in local_favorites:
        all_favorites.append({
            "id": movie["movieId"],
            "title": movie["title"],
            "genres": movie["genres"],
            "overview": movie["overview"],
            "release_date": movie["release_date"],
            "vote_average": movie["vote_average"],
            "poster": movie["poster_url"] or "https://via.placeholder.com/150",
            "source": "local"
        })

    # Gọi TMDb API cho mỗi tmdbId
    for fav in tmdb_favs:
        tmdb_id = fav["tmdbId"]
        try:
            tmdb_response = requests.get(f"http://localhost:5000/movie_details_by_tmdb/{tmdb_id}")
            if tmdb_response.status_code == 200:
                data = tmdb_response.json()
                all_favorites.append({
                    "id": tmdb_id,
                    "title": data["title"],
                    "genres": data["genres"],
                    "overview": data["description"],
                    "release_date": data["release_date"],
                    "vote_average": data["vote_average"],
                    "poster": data["poster"],
                    "source": "tmdb"
                })
        except Exception as e:
            print(f"❌ Lỗi lấy TMDb cho ID {tmdb_id}: {e}")

    return jsonify(all_favorites)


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

    query = """
        SELECT movieId, title, genres, overview, release_date, vote_average
        FROM movies
        WHERE YEAR(release_date) BETWEEN %s AND %s
        ORDER BY vote_count DESC
        LIMIT 10
    """
    cursor.execute(query, (start_year, end_year))
    rows = cursor.fetchall()

    cursor.close()
    conn.close()

    results = []
    for row in rows:
        title = row["title"]
        details = get_movie_details(title)

        results.append({
            "movieId": row["movieId"],
            "title": title,
            "overview": row["overview"],
            "release_date": row["release_date"].isoformat() if row["release_date"] else None,
            "vote_average": row["vote_average"],
            "poster_path": details.get("poster", "https://via.placeholder.com/150"),
            "genres": details.get("genres", "")
        })

    return jsonify(results)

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

    query = """
        SELECT movieId, title, genres, overview, release_date, vote_average, runtime
        FROM movies
        WHERE runtime BETWEEN %s AND %s
        ORDER BY vote_count DESC
        LIMIT 10
    """
    cursor.execute(query, (min_minutes, max_minutes))
    rows = cursor.fetchall()

    cursor.close()
    conn.close()

    results = []
    for row in rows:
        title = row["title"]
        details = get_movie_details(title)

        results.append({
            "movieId": row["movieId"],
            "title": title,
            "overview": row["overview"],
            "release_date": row["release_date"].isoformat() if row["release_date"] else None,
            "vote_average": row["vote_average"],
            "poster_path": details.get("poster", "https://via.placeholder.com/150"),
            "genres": details.get("genres", "")
        })

    return jsonify(results)

@app.route('/api/movies/by_studio', methods=['GET'])
def get_movies_by_studio():
    studio = request.args.get('group')  # ví dụ: "Lucasfilm"

    if not studio:
        return jsonify({"error": "Missing group parameter"}), 400

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    query = """
        SELECT movieId, title, genres, overview, release_date, vote_average, runtime
        FROM movies
        WHERE production_companies LIKE %s
        ORDER BY vote_count DESC
        LIMIT 10
    """
    cursor.execute(query, (f"%{studio}%",))
    rows = cursor.fetchall()

    cursor.close()
    conn.close()

    results = []
    for row in rows:
        title = row["title"]
        details = get_movie_details(title)

        results.append({
            "movieId": row["movieId"],
            "title": title,
            "overview": row["overview"],
            "release_date": row["release_date"].isoformat() if row["release_date"] else None,
            "vote_average": row["vote_average"],
            "poster_path": details.get("poster", "https://via.placeholder.com/150"),
            "genres": details.get("genres", "")
        })

    return jsonify(results)

@app.route('/api/movies/by_country', methods=['GET'])
def get_movies_by_country():
    country = request.args.get('group')

    if not country:
        return jsonify({"error": "Missing group parameter"}), 400

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    query = """
        SELECT movieId, title, genres, overview, release_date, vote_average, runtime
        FROM movies
        WHERE production_countries LIKE %s
        ORDER BY vote_count DESC
        LIMIT 10
    """
    cursor.execute(query, (f"%{country}%",))
    rows = cursor.fetchall()

    cursor.close()
    conn.close()

    results = []
    for row in rows:
        title = row["title"]
        details = get_movie_details(title)

        results.append({
            "movieId": row["movieId"],
            "title": title,
            "overview": row["overview"],
            "release_date": row["release_date"].isoformat() if row["release_date"] else None,
            "vote_average": row["vote_average"],
            "poster_path": details.get("poster", "https://via.placeholder.com/150"),
            "genres": details.get("genres", "")
        })
    return jsonify(results)

@app.route('/get_reviews', methods=['GET'])
def get_reviews():
    """Luôn trả về 10 đánh giá phim gần nhất từ tất cả người dùng, kèm username"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Không phân biệt đăng nhập hay chưa → luôn lấy chung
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

        for review in reviews:
            movie_id = review["movieId"]

            # ✅ Ưu tiên poster_update trước
            poster_url = review.get("poster_update") or review.get("poster_url")

            if not poster_url or poster_url.strip() == "":
                # Nếu vẫn chưa có thì gọi API TMDB để bổ sung
                details = get_movie_details(review["title"])
                poster_url = details.get("poster", "https://via.placeholder.com/200x280?text=No+Image")

                # Cập nhật vào cột poster_url trong DB
                cursor.execute("UPDATE movies SET poster_url = %s WHERE movieId = %s", (poster_url, movie_id))
                conn.commit()

            review["poster"] = poster_url

            # Nếu không có video_url thì fallback mặc định
            review["video_url"] = review.get("video_url") or "static/movies/Minions_2015.mp4"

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
    user_id = session.get("user_id")
    if not user_id:
        return jsonify([])

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        # Lấy movieId, title, tmdbId và watched_at
        query = """
            SELECT m.movieId, m.title, m.tmdbId, m.poster_url, h.watched_at
            FROM watch_history h
            JOIN movies m ON h.movieId = m.movieId
            WHERE h.userId = %s
            ORDER BY h.watched_at DESC
            LIMIT 20
        """
        cursor.execute(query, (user_id,))
        results = cursor.fetchall()

        final_results = []

        for row in results:
            poster = row["poster_url"] or None
            tmdb_id = row["tmdbId"]

            # Nếu chưa có poster thì gọi TMDb API
            if not poster and tmdb_id:
                try:
                    tmdb_response = requests.get(f"http://localhost:5000/movie_details_by_tmdb/{tmdb_id}")
                    if tmdb_response.status_code == 200:
                        tmdb_data = tmdb_response.json()
                        poster = tmdb_data.get("poster")
                except Exception as e:
                    print(f"❌ Lỗi gọi TMDb API cho tmdbId={tmdb_id}: {e}")

            final_results.append({
                "movieId": row["movieId"],
                "title": row["title"],
                "poster": poster or "https://via.placeholder.com/150",  # fallback ảnh tạm
                "watched_at": row["watched_at"]
            })

        return jsonify(final_results)

    except Exception as e:
        return jsonify({"error": str(e)})
    finally:
        cursor.close()
        conn.close()

@app.route("/watch_history")
def watch_history_page():
    if not session.get("user_id"):
        return redirect("/login")
    return render_template("watch_history.html")



@app.route('/')
def index():
    is_logged_in = "user_id" in session
    return render_template("index.html", is_logged_in=is_logged_in)


if __name__ == '__main__':
    app.run(debug=True)





