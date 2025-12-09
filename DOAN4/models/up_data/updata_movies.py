import pandas as pd
import mysql.connector
import ast

# 📌 Đọc file CSV
df = pd.read_csv("C:/Users/lequo/Downloads/movies_metadata.csv", low_memory=False)

# 📌 Giữ lại cả cột poster_path
df = df[['id', 'title', 'genres', 'overview', 'release_date', 'runtime',
         'vote_average', 'vote_count', 'production_companies', 'production_countries',
         'popularity', 'poster_path']].fillna('')

# 📌 Kết nối MySQL
conn = mysql.connector.connect(
    host="localhost",
    user="lequocdai",
    password="",
    database="movies_recommendation"
)
cursor = conn.cursor()

# 📌 Chuyển đổi id → movieId
df['movieId'] = pd.to_numeric(df['id'], errors='coerce')
df.dropna(subset=['movieId'], inplace=True)
df['movieId'] = df['movieId'].astype(int)

# 📌 Chuyển đổi dạng số
df['runtime'] = pd.to_numeric(df['runtime'], errors='coerce').fillna(0).astype(int)
df['vote_average'] = pd.to_numeric(df['vote_average'], errors='coerce').fillna(0).astype(float)
df['vote_count'] = pd.to_numeric(df['vote_count'], errors='coerce').fillna(0).astype(int)
df['popularity'] = pd.to_numeric(df['popularity'], errors='coerce').fillna(0).astype(float)
df['release_date'] = pd.to_datetime(df['release_date'], errors='coerce').dt.date

# 📌 Hàm parse dữ liệu JSON trong genres / production
def parse_names(field_str):
    try:
        items = ast.literal_eval(field_str)
        return ", ".join([item['name'] for item in items if isinstance(item, dict)])
    except:
        return ""

df['genres'] = df['genres'].apply(parse_names)
df['production_companies'] = df['production_companies'].apply(parse_names)
df['production_countries'] = df['production_countries'].apply(parse_names)

# 📌 Tạo link poster đầy đủ
def make_poster_url(path):
    if path and isinstance(path, str) and path.strip() != "":
        return f"https://image.tmdb.org/t/p/w500{path}"
    else:
        return "https://via.placeholder.com/200x280?text=No+Image"

df['poster_url'] = df['poster_path'].apply(make_poster_url)

# 📌 Câu lệnh SQL
sql = """
INSERT INTO movies (
    movieId, title, genres, overview, release_date, runtime,
    vote_average, vote_count, production_companies, production_countries, popularity, poster_url
)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
ON DUPLICATE KEY UPDATE
    title=VALUES(title),
    genres=VALUES(genres),
    overview=VALUES(overview),
    release_date=VALUES(release_date),
    runtime=VALUES(runtime),
    vote_average=VALUES(vote_average),
    vote_count=VALUES(vote_count),
    production_companies=VALUES(production_companies),
    production_countries=VALUES(production_countries),
    popularity=VALUES(popularity),
    poster_url=VALUES(poster_url);
"""

# 📌 Chèn dữ liệu
for _, row in df.iterrows():
    cursor.execute(sql, (
        row['movieId'],
        row['title'],
        row['genres'],
        row['overview'],
        row['release_date'],
        row['runtime'],
        row['vote_average'],
        row['vote_count'],
        row['production_companies'],
        row['production_countries'],
        row['popularity'],
        row['poster_url']
    ))

conn.commit()
cursor.close()
conn.close()

print("✅ Dữ liệu (kèm poster) đã được nhập thành công!")
