import subprocess
import time
import threading
import requests


def run_rasa_server():
    """Chạy Rasa server"""
    print("🚀 Starting Rasa server...")
    subprocess.run(["rasa", "run", "--cors", "*", "--debug"])


def run_actions_server():
    """Chạy Rasa actions server"""
    print("🔧 Starting Rasa actions server...")
    subprocess.run(["rasa", "run", "actions"])


def train_rasa_model():
    """Train Rasa model"""
    print("🤖 Training Rasa model...")
    result = subprocess.run(["rasa", "train"], capture_output=True, text=True)
    if result.returncode == 0:
        print("✅ Model trained successfully!")
    else:
        print("❌ Training failed:", result.stderr)


if __name__ == "__main__":
    # Train model đầu tiên
    train_rasa_model()

    # Chạy actions server trong thread riêng
    actions_thread = threading.Thread(target=run_actions_server)
    actions_thread.daemon = True
    actions_thread.start()

    # Đợi một chút để actions server khởi động
    time.sleep(5)

    # Chạy main server
    run_rasa_server()