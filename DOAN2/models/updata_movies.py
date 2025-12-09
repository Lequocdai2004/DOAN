import pandas as pd
import mysql.connector
import ast

# 📌 Đọc file CSV
df = pd.read_csv("C:/Users/lequo/Downloads/movies_metadata.csv", low_memory=False)

# 📌 Chọn các cột cần thiết và thay thế NaN bằng chuỗi rỗng
df = df[['id', 'title', 'genres', 'overview']].fillna('')

# 📌 Kết nối MySQL
conn = mysql.connector.connect(
    host="localhost",
    user="lequocdai",
    password="",
    database="movies_recommendation"
)
cursor = conn.cursor()

# 📌 Chuyển đổi 'id' sang kiểu số nguyên, bỏ NaN hoặc lỗi
df['movieId'] = pd.to_numeric(df['id'], errors='coerce')
df.dropna(subset=['movieId'], inplace=True)
df['movieId'] = df['movieId'].astype(int)

# 📌 Hàm chuyển đổi genres JSON thành chuỗi thể loại
def parse_genres(genre_str):
    try:
        genres_list = ast.literal_eval(genre_str)
        return ", ".join([genre['name'] for genre in genres_list if isinstance(genre, dict)])
    except:
        return ""

df['genres'] = df['genres'].apply(parse_genres)

# 📌 Câu lệnh SQL để chèn dữ liệu (hoặc cập nhật nếu trùng `movieId`)
sql = """
INSERT INTO movies (movieId, title, genres, overview)
VALUES (%s, %s, %s, %s)
ON DUPLICATE KEY UPDATE title=VALUES(title), genres=VALUES(genres), overview=VALUES(overview);
"""

# 📌 Lặp qua từng dòng và chèn vào MySQL
for index, row in df.iterrows():
    cursor.execute(sql, (row['movieId'], row['title'], row['genres'], row['overview']))

# 📌 Lưu thay đổi và đóng kết nối
conn.commit()
cursor.close()
conn.close()
print("✅ Dữ liệu đã được nhập thành công!")
