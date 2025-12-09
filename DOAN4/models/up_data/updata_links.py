
import pandas as pd
import mysql.connector

# Kết nối MySQL
conn = mysql.connector.connect(
    host="localhost",
    user="lequocdai",
    password="",  # nếu bạn có mật khẩu thì ghi vào đây
    database="movies_recommendation"
)
cursor = conn.cursor()

# Đọc dữ liệu links.csv
df_links = pd.read_csv("C:/Users/lequo/Downloads/links.csv", usecols=['movieId', 'tmdbId'])
df_links.dropna(inplace=True)  # Xóa dữ liệu rỗng
df_links['movieId'] = df_links['movieId'].astype(int)
df_links['tmdbId'] = df_links['tmdbId'].astype(int)

# ✅ Lấy danh sách movieId đã có trong bảng movies
cursor.execute("SELECT movieId FROM movies")
existing_movie_ids = set(row[0] for row in cursor.fetchall())

# ✅ Giữ lại chỉ những dòng có movieId tồn tại
df_links = df_links[df_links['movieId'].isin(existing_movie_ids)]

# Nhập dữ liệu vào MySQL
sql = """
    INSERT INTO links (movieId, tmdbId)
    VALUES (%s, %s)
    ON DUPLICATE KEY UPDATE tmdbId=VALUES(tmdbId)
"""
cursor.executemany(sql, list(df_links.itertuples(index=False, name=None)))

conn.commit()
cursor.close()
conn.close()
print("✅ Đã nhập dữ liệu `links.csv` vào MySQL thành công!")

# import pandas as pd
# import mysql.connector
#
# # ✅ Kết nối tới MySQL
# conn = mysql.connector.connect(
#     host="localhost",
#     user="lequocdai",
#     password="",
#     database="movies_recommendation"
# )
# cursor = conn.cursor()
#
# # ✅ Đọc dữ liệu từ file links.csv
# df_links = pd.read_csv("C:/Users/lequo/Downloads/links.csv", usecols=['movieId', 'imdbId', 'tmdbId'])
#
# # ✅ Xử lý dữ liệu
# df_links.dropna(inplace=True)
# df_links = df_links.astype({'movieId': int, 'imdbId': int, 'tmdbId': int})
#
# # ✅ Lọc movieId đã tồn tại trong bảng movies
# cursor.execute("SELECT movieId FROM movies")
# existing_movie_ids = set(row[0] for row in cursor.fetchall())
# df_links = df_links[df_links['movieId'].isin(existing_movie_ids)]
#
# # ✅ Nhập dữ liệu vào bảng links
# sql = """
# INSERT INTO links (movieId, imdbId, tmdbId)
# VALUES (%s, %s, %s)
# ON DUPLICATE KEY UPDATE
#     imdbId = VALUES(imdbId),
#     tmdbId = VALUES(tmdbId)
# """
#
# cursor.executemany(sql, df_links[['movieId', 'imdbId', 'tmdbId']].values.tolist())
#
# # ✅ Lưu thay đổi và đóng kết nối
# conn.commit()
# cursor.close()
# conn.close()
#
# print("✅ Dữ liệu từ 'links.csv' đã được nhập vào bảng `links` thành công!")



