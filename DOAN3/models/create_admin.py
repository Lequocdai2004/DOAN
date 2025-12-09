from werkzeug.security import generate_password_hash

hash = generate_password_hash("2004")
print(hash)
