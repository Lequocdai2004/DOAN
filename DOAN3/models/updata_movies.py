import pandas as pd
import mysql.connector
import ast

# 📌 Đọc file CSV
df = pd.read_csv("C:/Users/lequo/Downloads/movies_metadata.csv", low_memory=False)

# 📌 Chọn các cột cần thiết và thay thế NaN bằng chuỗi rỗng
df = df[['id', 'title', 'genres', 'overview', 'release_date', 'runtime',
         'vote_average', 'vote_count', 'production_companies', 'production_countries', 'popularity']].fillna('')

# 📌 Kết nối MySQL
conn = mysql.connector.connect(
    host="localhost",
    user="lequocdai",
    password="",
    database="movies_recommendation"
)
cursor = conn.cursor()

# 📌 Chuyển đổi 'id' sang movieId dạng số nguyên
df['movieId'] = pd.to_numeric(df['id'], errors='coerce')
df.dropna(subset=['movieId'], inplace=True)
df['movieId'] = df['movieId'].astype(int)

# 📌 Chuyển đổi các cột dạng số
df['runtime'] = pd.to_numeric(df['runtime'], errors='coerce').fillna(0).astype(int)
df['vote_average'] = pd.to_numeric(df['vote_average'], errors='coerce').fillna(0).astype(float)
df['vote_count'] = pd.to_numeric(df['vote_count'], errors='coerce').fillna(0).astype(int)
df['popularity'] = pd.to_numeric(df['popularity'], errors='coerce').fillna(0).astype(float)

# 📌 Chuyển đổi release_date sang kiểu ngày
df['release_date'] = pd.to_datetime(df['release_date'], errors='coerce').dt.date

# 📌 Hàm chuyển đổi genres, production_companies, production_countries
def parse_names(field_str):
    try:
        items = ast.literal_eval(field_str)
        return ", ".join([item['name'] for item in items if isinstance(item, dict)])
    except:
        return ""

df['genres'] = df['genres'].apply(parse_names)
df['production_companies'] = df['production_companies'].apply(parse_names)
df['production_countries'] = df['production_countries'].apply(parse_names)

# 📌 Câu lệnh SQL thêm dữ liệu (hoặc cập nhật nếu trùng movieId)
sql = """
INSERT INTO movies (
    movieId, title, genres, overview, release_date, runtime,
    vote_average, vote_count, production_companies, production_countries, popularity
)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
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
    popularity=VALUES(popularity);
"""

# 📌 Lặp qua từng dòng và chèn vào cơ sở dữ liệu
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
        row['popularity']
    ))

# 📌 Lưu thay đổi và đóng kết nối
conn.commit()
cursor.close()
conn.close()

print("✅ Dữ liệu đã được nhập thành công!")


