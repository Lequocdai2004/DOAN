import pandas as pd
import os
import joblib
import logging
import ast
import requests
import mysql.connector
from flask import Flask, request, jsonify, render_template, session, url_for
from flask_session import Session
from surprise import SVD, Dataset, Reader, KNNBasic
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.cluster import MiniBatchKMeans
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy import create_engine


MODEL_PATH = "models/svd_model.pkl"
COUNT_PATH = "models/last_training_count.txt"
KNN_MODEL_PATH = "models/knn_model.pkl"
KNN_COUNT_PATH = "models/last_training_count_knn.txt"
RETRAIN_THRESHOLD = 100

app = Flask(__name__, template_folder='templates')
app.config["SESSION_TYPE"] = "filesystem"
app.config["SECRET_KEY"] = "supersecretkey"
app.config["SESSION_PERMANENT"] = False
Session(app)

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


TMDB_API_KEY = "aa4569b576f6db853f92b5ceab99a2e5"
TMDB_BASE_URL = "https://api.themoviedb.org/3"

def get_movie_details(title):
    """Lấy poster + genres từ TMDb API theo title (tự động gọi thêm chi tiết)"""
    search_url = f"{TMDB_BASE_URL}/search/movie?api_key={TMDB_API_KEY}&query={title}"
    search_response = requests.get(search_url).json()

    if search_response.get("results"):
        movie = search_response["results"][0]
        poster_path = movie.get("poster_path")
        poster_url = f"https://image.tmdb.org/t/p/w500{poster_path}" if poster_path else "https://via.placeholder.com/150"

        movie_id = movie.get("id")
        if movie_id:
            detail_url = f"{TMDB_BASE_URL}/movie/{movie_id}?api_key={TMDB_API_KEY}&language=en-US"
            detail_response = requests.get(detail_url).json()
            genres = ", ".join([g["name"] for g in detail_response.get("genres", [])])
        else:
            genres = ""

        return {
            "poster": poster_url,
            "genres": genres
        }

    return {
        "poster": "https://via.placeholder.com/150",
        "genres": ""
    }

@app.route('/movie_details/<int:movie_id>', methods=['GET'])
def movie_details(movie_id):
    """API lấy thông tin chi tiết phim từ MySQL"""
    try:
        print(f"🔍 Nhận request cho movieId = {movie_id}")

        query = f"SELECT title, genres, overview FROM movies WHERE movieId = {movie_id}"
        print(f"🛠 Query: {query}")

        movie_info = pd.read_sql(query, engine)

        if movie_info.empty:
            print("⚠️ Không tìm thấy phim!")
            return jsonify({"error": "Không tìm thấy phim!"}), 404

        movie = movie_info.iloc[0]
        poster_url = get_movie_details(movie["title"])

        response_data = {
            "title": movie["title"],
            "genres": movie["genres"] if pd.notna(movie["genres"]) else "Không có thông tin",
            "description": movie["overview"] if pd.notna(movie["overview"]) else "Không có mô tả",
            "poster": poster_url if isinstance(poster_url, str) else poster_url.get("poster", "https://via.placeholder.com/150")  # ✅ Fix lỗi object
        }

        print(f"✅ API Response: {response_data}")  # 🔥 Debug dữ liệu

        return jsonify(response_data)

    except Exception as e:
        print(f"❌ Lỗi API movie_details: {e}")
        return jsonify({"error": f"Lỗi server! Chi tiết: {str(e)}"}), 500

@app.route('/movie_details_by_tmdb/<int:tmdb_id>', methods=['GET'])
def movie_details_by_tmdb(tmdb_id):
    """API lấy thông tin phim từ TMDb API theo tmdbId"""
    try:
        print(f"🔍 Nhận request cho tmdbId = {tmdb_id}")

        url = f"https://api.themoviedb.org/3/movie/{tmdb_id}?api_key={TMDB_API_KEY}&language=en-US"
        response = requests.get(url)
        data = response.json()

        if response.status_code != 200:
            print("⚠️ Không tìm thấy phim trên TMDb!")
            return jsonify({"error": "Không tìm thấy phim trên TMDb!"}), 404

        movie_details = {
            "title": data.get("title", "Không rõ"),
            "genres": ", ".join([g["name"] for g in data.get("genres", [])]),
            "description": data.get("overview", "Không có mô tả"),
            "poster": f"https://image.tmdb.org/t/p/w500{data.get('poster_path', '')}" if data.get('poster_path') else "https://via.placeholder.com/150"
        }

        print(f"✅ API Response: {movie_details}")
        return jsonify(movie_details)

    except Exception as e:
        print(f"❌ Lỗi API movie_details_by_tmdb: {e}")
        return jsonify({"error": f"Lỗi server! Chi tiết: {str(e)}"}), 500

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

        title_matches = movies[movies['title'].str.lower().str.contains(query.lower(), na=False)]

        if not title_matches.empty:
            for _, row in title_matches.head(5).iterrows():
                movie_title = row['title']
                movie_overview = row['overview']
                movie_id = row.get('id')

                titles_added.add(movie_title.lower())

                details = get_movie_details(movie_title)

                results.append({
                    'movieId': movie_id,
                    'title': movie_title,
                    'overview': movie_overview,
                    'similarity_score': '1.00',
                    'poster_path': details.get('poster', 'https://via.placeholder.com/150'),
                    'genres': details.get('genres', '')
                })

        search_results = search_similar_movies(query, tfidf_matrix, tfidf, movies)

        for result in search_results:
            title = result['title']
            if title.lower() in titles_added:
                continue

            movie_id = next((m['id'] for _, m in movies.iterrows() if m['title'] == title), None)
            details = get_movie_details(title)

            results.append({
                'movieId': movie_id,
                'title': title,
                'overview': result['overview'],
                'similarity_score': result['similarity_score'],
                'poster_path': details.get('poster', 'https://via.placeholder.com/150'),
                'genres': details.get('genres', '')
            })

        if not results:
            return jsonify({'results': [], 'message': 'No movies found.'})

        return jsonify({'results': results[:10]})


    except Exception as e:
        logging.exception("🔥 Error in /search_movies:")
        return jsonify({'error': f'Server error: {str(e)}'}), 500


@app.route('/search_by_genre', methods=['POST'])
def search_by_genre():
    genre = request.form.get('genre')
    if not genre:
        return jsonify({'results': []})

    filtered_movies = movies[movies['genres'].str.contains(genre, case=False, na=False)]

    results = []
    for _, movie in filtered_movies.head(10).iterrows():
        movie_id = int(movie['id'])
        movie_title = movie['title']
        movie_overview = movie['overview']

        details = get_movie_details(movie_title)

        results.append({
            'movieId': movie_id,
            'title': movie_title,
            'overview': movie_overview,
            'poster_path': details.get('poster', 'https://via.placeholder.com/180'),
            'genres': details.get('genres', '')
        })

    return jsonify({'results': results})


def get_rating_count(conn):
    count_query = "SELECT COUNT(*) as count FROM ratings"
    return pd.read_sql(count_query, conn).iloc[0]["count"]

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
    data = Dataset.load_from_df(train_df[['userId', 'tmdbId', 'rating']], reader)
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
        new_ratings = pd.read_sql(query, conn)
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
            watched_movies = pd.read_sql(watched_movies_query, conn)
            watched_movie_ids = set(watched_movies["movieId"].dropna().astype(int))

            all_movie_ids_query = "SELECT DISTINCT movieId FROM movies"
            all_movie_ids = set(pd.read_sql(all_movie_ids_query, conn)["movieId"])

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
            movie_data = pd.read_sql(movie_data_query, conn)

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
        watched_movies = pd.read_sql(watched_movies_query, conn)

        watched_links_query = "SELECT movieId, tmdbId FROM links WHERE tmdbId IS NOT NULL"
        watched_links = pd.read_sql(watched_links_query, conn)

        watched_movies = watched_movies.merge(watched_links, on="movieId", how="left")
        watched_tmdb_ids = set(watched_movies["tmdbId"].dropna().astype(int))


        rated_movies_query = f"SELECT DISTINCT movieId FROM ratings WHERE userId = {user_id} AND rating IS NOT NULL"
        rated_movies = set(pd.read_sql(rated_movies_query, conn)["movieId"].dropna().astype(int))


        all_tmdb_ids_query = "SELECT DISTINCT tmdbId FROM links WHERE tmdbId IS NOT NULL"
        all_tmdb_ids = set(pd.read_sql(all_tmdb_ids_query, conn)["tmdbId"])
        unseen_movies = list(all_tmdb_ids - watched_tmdb_ids - rated_movies)

        if not unseen_movies:
            return []

        current_count = get_rating_count(conn)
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
        movie_data = pd.read_sql(movie_data_query, conn)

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

    user_id = session["user_id"]
    recommended_movies = recommend_movies(user_id)

    print("🔍 Danh sách phim gợi ý:", recommended_movies)

    if not recommended_movies or not isinstance(recommended_movies, list):
        return jsonify({"success": False, "message": "Không có dữ liệu gợi ý!"})

    return jsonify({"success": True, "movies": recommended_movies})


@app.route('/check_login')
def check_login():
    print("🔍 Kiểm tra session hiện tại:", dict(session))
    logged_in = "user_id" in session
    return jsonify({"logged_in": logged_in})

@app.route('/login', methods=['POST'])
def login():
    data = request.json
    username, password = data.get("username"), data.get("password")

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT userId FROM users WHERE username=%s AND password=%s", (username, password))
    user = cursor.fetchone()

    cursor.close()
    conn.close()

    if user:
        session["user_id"] = user[0]
        print(f"🔹 User {user[0]} đã đăng nhập!")
        print(session)

        return jsonify({"success": True, "message": " ✅ Đăng nhập thành công!", "redirect": url_for('index')})

    return jsonify({"success": False, "message": "Sai tên đăng nhập hoặc mật khẩu!"})


@app.route('/logout', methods=['POST'])
def logout():
    session.pop("user_id", None)
    return jsonify({"success": True, "message": "Đã đăng xuất!"})


@app.route('/rate_movie', methods=['POST'])
def rate_movie():
    """API cho phép người dùng đánh giá phim kèm bình luận, kiểm tra tránh trùng lặp"""

    if "user_id" not in session:
        return jsonify({"success": False, "message": "🔒 Bạn cần đăng nhập để đánh giá phim!"})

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

            new_ratings = pd.read_sql("SELECT userId, movieId, rating FROM ratings", conn)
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


@app.route('/top_rated_movies', methods=['GET'])
def top_rated_movies():
    """Lấy danh sách top 10 phim được đánh giá cao nhất"""

    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        cursor.execute("""
            SELECT movies.movieId, movies.title, movies.genres, movies.overview, 
                   AVG(ratings.rating) AS avg_rating
            FROM ratings
            JOIN movies ON ratings.movieId = movies.movieId
            GROUP BY movies.movieId, movies.title, movies.genres, movies.overview
            ORDER BY avg_rating DESC
            LIMIT 10
        """)
        movies_data = cursor.fetchall()

        if not movies_data:
            return jsonify({"error": "Không có dữ liệu!"}), 404

        top_movies = []
        for row in movies_data:
            movie_id, title, genres, overview, avg_rating = row
            details = get_movie_details(title)

            top_movies.append({
                "movieId": movie_id,
                "title": title,
                "genres": genres,
                "description": overview,
                "rating": round(avg_rating, 2),
                "poster": details.get("poster", None)
            })

        return jsonify(top_movies)

    except mysql.connector.Error as e:
        return jsonify({"error": f"Lỗi database: {e}"}), 500

    finally:
        cursor.close()
        conn.close()


@app.route('/get_reviews', methods=['GET'])
def get_reviews():
    """Lấy 5 đánh giá phim gần đây nhất - công khai hoặc cá nhân tùy theo đăng nhập"""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # Kiểm tra nếu người dùng đã đăng nhập
        user_id = session.get("user_id")

        if user_id:
            # Nếu đã đăng nhập: lấy 5 review của chính user đó
            query = """
                SELECT r.movieId, r.rating, r.comment, m.title
                FROM ratings r
                JOIN movies m ON r.movieId = m.movieId
                WHERE r.userId = %s
                ORDER BY r.timestamp DESC
                LIMIT 5
            """
            cursor.execute(query, (user_id,))
        else:
            query = """
                SELECT r.movieId, r.rating, r.comment, m.title
                FROM ratings r
                JOIN movies m ON r.movieId = m.movieId
                ORDER BY r.timestamp DESC
                LIMIT 5
            """
            cursor.execute(query)

        reviews = cursor.fetchall()

        for review in reviews:
            details = get_movie_details(review["title"])
            review["poster"] = details.get("poster", None)

        return jsonify({"success": True, "reviews": reviews})

    except mysql.connector.Error as e:
        return jsonify({"success": False, "message": f"Lỗi database: {e}"}), 500

    finally:
        cursor.close()
        conn.close()


@app.route('/')
def index():
    return render_template('index.html')

if __name__ == '__main__':
    app.run(debug=True)





