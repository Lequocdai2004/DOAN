import pandas as pd
import mysql.connector

# Đọc file ratings.csv
df_ratings = pd.read_csv("C:/Users/lequo/Downloads/ratings.csv")

print("📊 Tổng số dòng ratings.csv:", len(df_ratings))
print("📊 Số userId duy nhất:", df_ratings['userId'].nunique())
print("📊 Số movieId duy nhất:", df_ratings['movieId'].nunique())
print(df_ratings.head())

print(f"📊 Tổng số dòng trước khi lọc: {len(df_ratings)}")

# ✅ Không cần chuyển đổi timestamp sang datetime, giữ nguyên giá trị gốc
df_ratings['timestamp'] = df_ratings['timestamp'].astype(int)

# Kết nối MySQL
conn = mysql.connector.connect(
    host="localhost",
    user="lequocdai",
    password="",
    database="movies_recommendation"
)
cursor = conn.cursor()

# 🔍 Lấy danh sách userId từ ratings.csv (loại bỏ trùng lặp)
user_ids = df_ratings['userId'].unique().tolist()

# 🛠 Thêm từng userId vào bảng users nếu chưa có
print(f"👤 Đang thêm {len(user_ids)} userId vào bảng users...")
for user_id in user_ids:
    try:
        cursor.execute("INSERT INTO users (userId, username, password) VALUES (%s, %s, %s) ON DUPLICATE KEY UPDATE userId = userId",
                       (user_id, f"user_{user_id}", "default_password"))
    except Exception as e:
        print(f"❌ Lỗi khi thêm userId {user_id}: {e}")

# ✅ Lưu thay đổi
conn.commit()
print("🎉 Hoàn thành nhập userId vào bảng users!")

# Lấy danh sách userId và movieId hợp lệ
cursor.execute("SELECT userId FROM users")
valid_users = set(row[0] for row in cursor.fetchall())

cursor.execute("SELECT movieId FROM movies")
valid_movies = set(row[0] for row in cursor.fetchall())

print("👤 Số lượng user hợp lệ trong DB:", len(valid_users))
print("🎬 Số lượng movie hợp lệ trong DB:", len(valid_movies))

# Lọc dữ liệu hợp lệ
df_ratings = df_ratings[df_ratings['userId'].isin(valid_users)]
df_ratings = df_ratings[df_ratings['movieId'].isin(valid_movies)]

df_ratings = df_ratings[df_ratings['userId'].isin(valid_users)]
print(f"📊 Số dòng sau khi lọc userId: {len(df_ratings)}")

df_ratings = df_ratings[df_ratings['movieId'].isin(valid_movies)]
print(f"📊 Số dòng sau khi lọc movieId: {len(df_ratings)}")

print(f"📂 Số dòng trong file CSV: {len(df_ratings)}")


# ✅ Chuyển dữ liệu sang tuple để chèn vào MySQL
data_to_insert = list(df_ratings.itertuples(index=False, name=None))

# Câu lệnh SQL để chèn dữ liệu
sql = """
INSERT INTO ratings (userId, movieId, rating, timestamp)
VALUES (%s, %s, %s, %s)

"""

batch_size = 5000

print(f"🔍 Ví dụ dòng đầu tiên: {data_to_insert[0]}")
print(f"📌 Số lượng cột SQL: {sql.count('%s')}")
print(f"📌 Số lượng giá trị trong tuple: {len(data_to_insert[0])}")

# Nhập dữ liệu theo từng batch để tránh quá tải MySQL
try:
    for i in range(0, len(data_to_insert), batch_size):
        batch = data_to_insert[i:i+batch_size]
        cursor.executemany(sql, batch)
        conn.commit()
        print(f"✅ Đã nhập {i+len(batch)}/{len(data_to_insert)} dòng...")

    print("🎉 Nhập dữ liệu ratings thành công!")
except Exception as e:
    conn.rollback()
    print(f"❌ Lỗi khi nhập dữ liệu: {e}")

# Đóng kết nối
cursor.close()
conn.close()
# import pandas as pd
# import mysql.connector
#
# # ✅ Đọc file ratings.csv
# df_ratings = pd.read_csv("C:/Users/lequo/Downloads/ratings.csv")
# print("📊 Tổng số dòng ratings.csv:", len(df_ratings))
# print("📊 Số userId duy nhất:", df_ratings['userId'].nunique())
# print("📊 Số movieId duy nhất:", df_ratings['movieId'].nunique())
# print(df_ratings.head())
#
# # ✅ Chuyển timestamp về int
# df_ratings['timestamp'] = df_ratings['timestamp'].astype(int)
#
# # ✅ Kết nối MySQL
# conn = mysql.connector.connect(
#     host="localhost",
#     user="lequocdai",
#     password="",
#     database="movies_recommendation"
# )
# cursor = conn.cursor()
#
# # ✅ Thêm userId vào bảng users nếu chưa có
# user_ids = df_ratings['userId'].unique().tolist()
# print(f"👤 Đang thêm {len(user_ids)} userId vào bảng users...")
#
# for user_id in user_ids:
#     try:
#         cursor.execute("""
#             INSERT INTO users (userId, username, password)
#             VALUES (%s, %s, %s)
#             ON DUPLICATE KEY UPDATE userId = userId
#         """, (user_id, f"user_{user_id}", "default_password"))
#     except Exception as e:
#         print(f"❌ Lỗi khi thêm userId {user_id}: {e}")
#
# conn.commit()
# print("✅ Đã thêm userId vào bảng users.")
#
# # ✅ Lấy userId & movieId hợp lệ từ database
# cursor.execute("SELECT userId FROM users")
# valid_users = set(row[0] for row in cursor.fetchall())
#
# cursor.execute("SELECT movieId FROM movies")
# valid_movies = set(row[0] for row in cursor.fetchall())
#
# print(f"👥 User hợp lệ: {len(valid_users)} | 🎬 Movie hợp lệ: {len(valid_movies)}")
#
# # ✅ Lọc userId và movieId hợp lệ
# df_ratings = df_ratings[df_ratings['userId'].isin(valid_users) & df_ratings['movieId'].isin(valid_movies)]
# print(f"📂 Số dòng sau khi lọc user + movie hợp lệ: {len(df_ratings)}")
#
# # ✅ Chuẩn bị dữ liệu chèn vào bảng ratings
# data_to_insert = list(df_ratings.itertuples(index=False, name=None))
# sql = """
#     INSERT INTO ratings (userId, movieId, rating, timestamp)
#     VALUES (%s, %s, %s, %s)
# """
#
# # ✅ Batch insert để tránh quá tải
# batch_size = 5000
# try:
#     for i in range(0, len(data_to_insert), batch_size):
#         batch = data_to_insert[i:i+batch_size]
#         cursor.executemany(sql, batch)
#         conn.commit()
#         print(f"✅ Đã nhập {i+len(batch)}/{len(data_to_insert)} dòng...")
#
#     print("🎉 Nhập dữ liệu ratings thành công!")
# except Exception as e:
#     conn.rollback()
#     print(f"❌ Lỗi khi nhập dữ liệu: {e}")
#
# # ✅ Đóng kết nối
# cursor.close()
# conn.close()
