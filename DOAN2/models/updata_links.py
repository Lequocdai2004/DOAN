import pandas as pd
import mysql.connector

# Kết nối MySQL
conn = mysql.connector.connect(
    host="localhost",
    user="lequocdai",
    password="",
    database="movies_recommendation"
)
cursor = conn.cursor()

# Đọc dữ liệu links.csv
df_links = pd.read_csv("C:/Users/lequo/Downloads/links.csv", usecols=['movieId', 'tmdbId'])
df_links.dropna(inplace=True)  # Xóa dữ liệu rỗng

# Nhập dữ liệu vào MySQL
sql = "INSERT INTO links (movieId, tmdbId) VALUES (%s, %s) ON DUPLICATE KEY UPDATE tmdbId=VALUES(tmdbId)"
cursor.executemany(sql, list(df_links.itertuples(index=False, name=None)))

conn.commit()
cursor.close()
conn.close()
print("✅ Đã nhập dữ liệu `links.csv` vào MySQL thành công!")
