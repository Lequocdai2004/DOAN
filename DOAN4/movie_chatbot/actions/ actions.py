from typing import Any, Text, Dict, List
from rasa_sdk import Action, Tracker
from rasa_sdk.executor import CollectingDispatcher
from rasa_sdk.events import SlotSet, FollowupAction
import mysql.connector
import random
import json
import os
from difflib import SequenceMatcher
from datetime import datetime
import re

# File để lưu trữ các examples mới
FEEDBACK_FILE = "feedback_examples.json"
NLU_FILE = "data/nlu.yml"


def get_db_connection():
    try:
        conn = mysql.connector.connect(
            host="localhost",
            user="lequocdai",
            password="",
            database="movies_recommendation",
        )
        print("✅ MySQL connection successful!")
        return conn
    except mysql.connector.Error as err:
        print(f"❌ MySQL connection error: {err}")
        return None


def load_feedback_examples():
    """Load các examples từ feedback file"""
    try:
        if os.path.exists(FEEDBACK_FILE):
            with open(FEEDBACK_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                print(f"📂 Loaded {len(data)} feedback entries from {FEEDBACK_FILE}")
                return data
        else:
            print(f"📂 Feedback file does not exist: {FEEDBACK_FILE}")
            return {}
    except Exception as e:
        print(f"❌ Error loading feedback file: {e}")
        return {}


def save_feedback_examples(feedback_data):
    """Lưu các examples vào feedback file"""
    try:
        with open(FEEDBACK_FILE, 'w', encoding='utf-8') as f:
            json.dump(feedback_data, f, indent=2, ensure_ascii=False)
        print(f"💾 Saved {len(feedback_data)} feedback entries to {FEEDBACK_FILE}")
        print(f"📁 File path: {os.path.abspath(FEEDBACK_FILE)}")
        return True
    except Exception as e:
        print(f"❌ Error saving feedback file: {e}")
        return False


def extract_genre_from_message(message):
    """Trích xuất genre từ tin nhắn người dùng - FIXED VERSION"""
    message_lower = message.lower().strip().strip('\"\'')

    print(f"🔍 EXTRACT GENRE from: '{message_lower}'")

    # TỪ ĐIỂN CẢI THIỆN - SỬA LỖI MAPPING
    genre_synonyms = [
        # Fantasy - thêm nhiều từ đồng nghĩa
        ('fantasy',
         ['fantasy', 'magic', 'magical', 'mythical', 'wizard', 'wizards', 'dragon', 'dragons', 'sorcery', 'enchanted',
          'mythology']),

        # Sci-fi
        ('sci-fi',
         ['sci-fi', 'science fiction', 'scifi', 'space', 'future', 'alien', 'robots', 'cyberpunk', 'time travel',
          'futuristic']),

        # Horror
        ('horror',
         ['horror', 'scary', 'frightening', 'terrifying', 'spooky', 'haunted', 'ghost', 'zombie', 'monster', 'creepy']),

        # Action
        ('action',
         ['action', 'fight', 'fighting', 'battle', 'war', 'adventure', 'explosive', 'martial arts', 'combat']),

        # Comedy - THÊM "funny", "hilarious" NHƯNG KHÔNG THÊM "sad"
        ('comedy', ['comedy', 'funny', 'hilarious', 'humorous', 'comic', 'laughter', 'joke', 'comical']),

        # Romance
        ('romance', ['romance', 'love', 'romantic', 'relationship', 'dating', 'lovestory', 'heartwarming']),

        # Drama - THÊM "sad", "emotional", "tearjerker"
        ('drama',
         ['drama', 'emotional', 'serious', 'tragic', 'melodrama', 'sad', 'depressing', 'tearjerker', 'gloomy', 'somber',
          'melancholy']),

        # Thriller
        ('thriller', ['thriller', 'suspense', 'suspenseful', 'tense', 'mystery', 'crime', 'noir']),

        # Animation
        ('animation', ['animation', 'animated', 'cartoon', 'anime']),

        # Documentary
        ('documentary', ['documentary', 'documentaries', 'real life', 'biography', 'non-fiction']),
    ]

    # Ưu tiên 1: Tìm cụm từ dài trước (2+ từ)
    for genre, synonyms in genre_synonyms:
        for synonym in synonyms:
            if ' ' in synonym:  # Cụm từ
                if synonym in message_lower:
                    print(f"🎭 Found PHRASE '{synonym}' -> '{genre}'")
                    return genre

    # Ưu tiên 2: Tìm từ đơn (tách riêng từng từ)
    words = re.findall(r'\b\w+\b', message_lower)
    print(f"🔍 Words in message: {words}")

    for word in words:
        for genre, synonyms in genre_synonyms:
            if word in synonyms:
                print(f"🎭 Found WORD '{word}' -> '{genre}'")
                return genre

    print("❌ No genre found")
    return None


def find_similar_intent(user_message, threshold=0.3):
    """Tìm intent tương đồng với tin nhắn của user - ĐÃ CẢI THIỆN"""
    # Clean message
    user_message_clean = user_message.strip().strip('\"\'')
    user_lower = user_message_clean.lower()

    print(f"🔍 Finding intent for: '{user_message_clean}'")

    # XỬ LÝ ĐẶC BIỆT: Các cụm từ nên là ask_movie_recommendation
    general_recommendation_phrases = [
        'find movies for me',
        'find films for me',
        'find movies',
        'find films',
        'movies for me',
        'films for me',
        'suggest something',
        'what should i watch',
        'what to watch',
        'any movies'
    ]

    for phrase in general_recommendation_phrases:
        if phrase in user_lower:
            print(f"🎯 Special handling: '{phrase}' -> ask_movie_recommendation")
            return 'ask_movie_recommendation'

    # Intent keywords - MỞ RỘNG
    intent_keywords = {
        'greet': ['hello', 'hi', 'hey', 'good morning', 'good afternoon', 'greetings', 'whats up', 'howdy'],
        'goodbye': ['goodbye', 'bye', 'see you', 'farewell', 'later', 'take care', 'see ya'],
        'thank_you': ['thank you', 'thanks', 'thank you very much', 'appreciate', 'thanks a lot'],
        'ask_movie_recommendation': ['recommend', 'suggest', 'what should i watch', 'movie recommendations',
                                     'what movie', 'suggestion', 'recommendation', 'any good movies',
                                     'what to watch', 'movie suggestion', 'give me recommendations',
                                     'can you recommend', 'any recommendations', 'what do you recommend',
                                     'i need recommendations', 'looking for recommendations'],
        'ask_movie_by_genre': ['genre', 'type of movie', 'kind of movie', 'category', 'movies about', 'films about'],
        'ask_popular_movies': ['popular', 'trending', 'hot', 'most watched', 'box office', 'top movies',
                               'what\'s trending', 'popular now', 'hits', 'trending now'],
        'ask_new_movies': ['new', 'latest', 'recent', 'just released', 'new releases', 'recently released',
                           'what\'s new', 'newest', 'latest releases', 'just came out'],
        'search_movie': ['search', 'find', 'look up', 'information about', 'movie about', 'film about',
                         'tell me about', 'details of', 'show me', 'search for', 'find me'],
        'help': ['help', 'what can you do', 'how does this work', 'assistance', 'support', 'guide',
                 'what are your features', 'how to use'],
        'bot_challenge': ['who are you', 'are you robot', 'what are you', 'ai', 'created', 'human',
                          'are you real', 'what is your name', 'are you a bot']
    }

    best_match = None
    best_score = 0

    # Trích xuất genre
    genre = extract_genre_from_message(user_message_clean)

    # Ưu tiên: Nếu có genre và có từ khóa về movies/films
    if genre:
        movie_keywords = ['movie', 'movies', 'film', 'films', 'watch', 'see', 'show']
        if any(keyword in user_lower for keyword in movie_keywords):
            print(f"🎯 High priority: Found genre '{genre}' with movie keywords")
            # Tăng điểm rất cao cho ask_movie_by_genre
            if 'ask_movie_by_genre' in intent_keywords:
                score = 0.8  # Điểm cao để đảm bảo match
                if score > best_score:
                    best_score = score
                    best_match = 'ask_movie_by_genre'

    # Tách từ trong câu
    words = set(re.findall(r'\b\w+\b', user_lower))

    for intent, keywords in intent_keywords.items():
        score = 0
        keyword_set = set([k.lower() for k in keywords])

        # Tính điểm dựa trên số từ trùng
        common_words = words.intersection(keyword_set)
        score += len(common_words) * 2.0  # Tăng trọng số

        # Kiểm tra cụm từ
        for keyword in keywords:
            if ' ' in keyword and keyword in user_lower:
                score += 3.0  # Ưu tiên cụm từ dài
            elif keyword in user_lower:
                score += 1.5

        # Thêm điểm nếu có từ khóa chính
        primary_keywords = {
            'ask_movie_recommendation': ['recommend', 'suggest', 'recommendation'],
            'ask_movie_by_genre': ['genre', 'movies', 'films', 'watch'],
            'ask_popular_movies': ['popular', 'trending', 'top', 'hits'],
            'ask_new_movies': ['new', 'latest', 'recent', 'releases'],
            'search_movie': ['search', 'find', 'about', 'information'],
            'help': ['help', 'how', 'what can'],
            'greet': ['hello', 'hi', 'hey'],
            'goodbye': ['bye', 'goodbye', 'see you'],
            'thank_you': ['thank', 'thanks'],
            'bot_challenge': ['who', 'what are', 'robot']
        }

        if intent in primary_keywords:
            for primary_word in primary_keywords[intent]:
                if primary_word in user_lower:
                    score += 2.0

        # Tính độ tương đồng chuỗi
        for keyword in keywords:
            similarity = SequenceMatcher(None, user_lower, keyword).ratio()
            if similarity > 0.6:  # Giảm ngưỡng
                score += similarity * 1.5

        # Thêm điểm nếu có genre và intent là ask_movie_by_genre
        if genre and intent == 'ask_movie_by_genre':
            score += 5.0

        # Chuẩn hóa điểm số
        if len(keywords) > 0:
            normalized_score = score / (len(keywords) + 10)
        else:
            normalized_score = score

        print(f"  {intent}: {normalized_score:.2f}")

        if normalized_score > best_score and normalized_score >= threshold:
            best_score = normalized_score
            best_match = intent

    print(f"🔍 Similarity check: '{user_message_clean}' -> {best_match} (score: {best_score:.2f})")
    return best_match if best_score >= threshold else None


def log_feedback_always(user_message, intent, genre=None, has_results=True):
    """Luôn luôn lưu feedback, kể cả khi không qua fallback"""
    try:
        feedback_data = load_feedback_examples()
        message_key = user_message.lower().strip()

        if message_key not in feedback_data:
            print(f"📝 Logging feedback (always): '{user_message}'")

            feedback_entry = {
                'intent': intent,
                'timestamp': datetime.now().isoformat(),
                'added_to_nlu': False,
                'original_message': user_message,
                'has_results': has_results,
                'via_fallback': False  # Đánh dấu không qua fallback
            }

            if genre:
                feedback_entry['genre'] = genre

            feedback_data[message_key] = feedback_entry
            save_feedback_examples(feedback_data)

            # Cố gắng thêm vào NLU nếu không có kết quả
            if not has_results and intent == 'ask_movie_by_genre':
                add_example_to_nlu(user_message, intent, genre)
                feedback_data[message_key]['added_to_nlu'] = True
                save_feedback_examples(feedback_data)

            return True
        else:
            # Cập nhật nếu đã có
            if not has_results and not feedback_data[message_key].get('added_to_nlu', False):
                add_example_to_nlu(user_message, intent, genre)
                feedback_data[message_key]['added_to_nlu'] = True
                feedback_data[message_key]['has_results'] = has_results
                save_feedback_examples(feedback_data)

            return True

    except Exception as e:
        print(f"❌ Error logging feedback: {e}")
        return False

def add_example_to_nlu(user_message, intent, genre=None):
    """Thêm example mới vào file nlu.yml - ĐÃ SỬA"""
    try:
        # Clean message
        user_message_clean = user_message.strip().strip('\"\'')

        print(f"📝 Adding to NLU: '{user_message_clean}' -> {intent}")

        # Đọc file nlu.yml hiện tại
        if not os.path.exists(NLU_FILE):
            print(f"❌ NLU file not found: {NLU_FILE}")
            return False

        with open(NLU_FILE, 'r', encoding='utf-8') as f:
            lines = f.readlines()

        # Tìm vị trí của intent
        intent_found = False
        intent_start = -1
        examples_start = -1
        examples_end = -1

        for i, line in enumerate(lines):
            if f"- intent: {intent}" in line:
                intent_found = True
                intent_start = i
                continue

            if intent_found and "examples: |" in line:
                examples_start = i
                continue

            if intent_found and examples_start != -1:
                # Tìm dòng kết thúc examples (dòng trống hoặc intent mới)
                if i > examples_start and (line.strip() == '' or line.startswith('- intent:')):
                    examples_end = i
                    break

        if examples_end == -1:
            examples_end = len(lines)

        print(f"📄 Intent '{intent}' found at lines {intent_start}-{examples_end}")

        # Kiểm tra xem example đã tồn tại chưa
        existing_examples = ''.join(lines[examples_start:examples_end])
        if user_message_clean in existing_examples:
            print(f"ℹ️ Example already exists in {intent}")
            return True

        # Thêm example mới
        # Format: "    - [comedy](genre) movies" nếu có genre
        if genre and intent == 'ask_movie_by_genre':
            # Tìm từ chỉ genre trong message
            import re
            pattern = r'\b(' + '|'.join(
                re.escape(s) for s in [genre] + ['funny', 'scary', 'romantic', 'dramatic', 'emotional']) + r')\b'
            match = re.search(pattern, user_message_clean.lower())
            if match:
                genre_word = match.group(1)
                # Thay thế từ genre bằng [genre](genre)
                new_example = re.sub(r'\b' + re.escape(genre_word) + r'\b', f'[{genre_word}](genre)',
                                     user_message_clean, flags=re.IGNORECASE)
                example_line = f"    - {new_example}\n"
            else:
                example_line = f"    - {user_message_clean}\n"
        else:
            example_line = f"    - {user_message_clean}\n"

        # Chèn vào đúng vị trí
        lines.insert(examples_end, example_line)

        # Ghi lại file
        with open(NLU_FILE, 'w', encoding='utf-8') as f:
            f.writelines(lines)

        print(f"✅ Added new example to {intent}: '{user_message_clean}'")
        return True

    except Exception as e:
        print(f"❌ Error adding example to nlu: {e}")
        import traceback
        traceback.print_exc()

        # Fallback: Ghi vào file riêng
        try:
            backup_file = "learned_examples.yml"
            with open(backup_file, 'a', encoding='utf-8') as f:
                f.write(f"\n# Learned at {datetime.now().isoformat()}\n")
                f.write(f"- intent: {intent}\n")
                f.write(f"  examples: |\n")
                f.write(f"    - {user_message}\n")
            print(f"📁 Saved to backup file: {backup_file}")
            return True
        except:
            return False


class ActionFallbackWithLearning(Action):
    def name(self) -> Text:
        return "action_fallback_with_learning"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:

        user_message = tracker.latest_message.get('text', '')
        user_message_clean = user_message.strip().strip('\"\'')

        print(f"🔧 Fallback triggered for: '{user_message}' (cleaned: '{user_message_clean}')")

        # TRƯỚC HẾT: Reset các slot cũ nếu cần
        current_genre = tracker.get_slot("genre")
        current_movie_name = tracker.get_slot("movie_name")

        print(f"📊 Current slots - genre: {current_genre}, movie_name: {current_movie_name}")

        # Trích xuất genre từ tin nhắn mới
        extracted_genre = extract_genre_from_message(user_message_clean)
        print(f"🎭 Extracted genre from fallback: {extracted_genre}")

        # Tìm intent
        similar_intent = find_similar_intent(user_message_clean)

        # Xử lý đặc biệt cho "Find me scary movies" - ĐÂY LÀ VẤN ĐỀ!
        if "find me" in user_message_clean.lower() and "scary" in user_message_clean.lower():
            print(f"🎯 Special case: 'Find me scary movies' detected")
            # Reset genre slot trước
            return [
                SlotSet("genre", None),  # Xóa genre cũ
                SlotSet("movie_name", None),  # Xóa movie_name cũ
                SlotSet("genre", "horror"),  # Set genre mới
                FollowupAction("action_get_movies_by_genre")
            ]

        # LUÔN LUÔN LƯU FEEDBACK
        feedback_data = load_feedback_examples()
        message_key = user_message_clean.lower()

        if message_key not in feedback_data:
            print(f"📝 Recording new feedback for: '{user_message}'")

            # Xác định intent thực sự
            actual_intent = similar_intent
            if not actual_intent and extracted_genre:
                actual_intent = 'ask_movie_by_genre'
            elif not actual_intent:
                actual_intent = 'nlu_fallback'

            # Tạo entry feedback
            feedback_entry = {
                'intent': actual_intent,
                'timestamp': datetime.now().isoformat(),
                'added_to_nlu': False,
                'original_message': user_message
            }

            # Thêm genre nếu có
            if extracted_genre:
                feedback_entry['genre'] = extracted_genre

            feedback_data[message_key] = feedback_entry
            save_feedback_examples(feedback_data)
            print(f"💾 Saved feedback: '{user_message}' -> {actual_intent}")

            # Thử thêm vào NLU nếu có thể
            if actual_intent and actual_intent != 'nlu_fallback':
                try:
                    if add_example_to_nlu(user_message, actual_intent, extracted_genre):
                        feedback_data[message_key]['added_to_nlu'] = True
                        save_feedback_examples(feedback_data)
                        print(f"✅ Added to NLU: '{user_message}'")

                        # Thông báo cho user
                        if extracted_genre:
                            dispatcher.utter_message(
                                text=f"🎉 I learned something new! Now I know that when you say things like that, you want to watch {extracted_genre} movies!"
                            )
                        else:
                            dispatcher.utter_message(
                                text="🎉 Thanks! I'll remember this for next time!"
                            )
                    else:
                        print(f"⚠️ Could not add to NLU: '{user_message}'")
                except Exception as e:
                    print(f"⚠️ Error adding to NLU: {e}")
        else:
            print(f"📖 Feedback already exists for: '{user_message}'")

        if similar_intent:
            print(f"📚 Found similar intent: {similar_intent}")

            # Nếu có genre được trích xuất và intent là ask_movie_by_genre
            if extracted_genre and similar_intent == 'ask_movie_by_genre':
                print(f"🎯 Setting genre slot to: {extracted_genre}")
                return [
                    SlotSet("genre", extracted_genre),
                    FollowupAction("action_get_movies_by_genre")
                ]
            else:
                # Map intent sang action tương ứng
                action_map = {
                    'ask_movie_recommendation': 'action_recommend_movies',
                    'ask_movie_by_genre': 'action_get_movies_by_genre',
                    'ask_popular_movies': 'action_get_popular_movies',
                    'ask_new_movies': 'action_get_new_movies',
                    'search_movie': 'action_search_movie',
                    'help': 'utter_help',
                    'greet': 'utter_greet',
                    'goodbye': 'utter_goodbye',
                    'thank_you': 'utter_thank_you',
                    'bot_challenge': 'utter_iamabot'
                }

                next_action = action_map.get(similar_intent)
                if next_action:
                    return [FollowupAction(next_action)]
                else:
                    dispatcher.utter_message(text="I'm not sure how to help with that request.")
                    return []
        else:
            # Không tìm thấy intent tương đồng
            print(f"❓ No similar intent found for: '{user_message}'")

            # Kiểm tra nếu có genre
            if extracted_genre:
                print(f"🎯 Found genre '{extracted_genre}' but no intent. Defaulting to ask_movie_by_genre")

                # Cập nhật intent trong feedback
                if message_key in feedback_data and feedback_data[message_key]['intent'] == 'nlu_fallback':
                    feedback_data[message_key]['intent'] = 'ask_movie_by_genre'
                    feedback_data[message_key]['genre'] = extracted_genre
                    save_feedback_examples(feedback_data)

                # Set slot và chuyển đến action
                return [
                    SlotSet("genre", extracted_genre),
                    FollowupAction("action_get_movies_by_genre")
                ]
            else:
                dispatcher.utter_message(
                    text="I'm not sure what you're looking for. Try asking about:\n• Movie recommendations\n• Popular movies\n• New releases\n• Movies by genre (comedy, action, horror, etc.)\n• Search for specific movies\n\nOr type 'help' for more options."
                )
                return []


class ActionGetMoviesByGenre(Action):
    def name(self) -> Text:
        return "action_get_movies_by_genre"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:

        print("🔧 DEBUG: Running ActionGetMoviesByGenre - START")

        # Lấy message gốc
        user_message = tracker.latest_message.get('text', '')

        # Lấy genre từ slot hoặc từ entities
        genre = next(tracker.get_latest_entity_values("genre"), None)
        if not genre:
            genre = tracker.get_slot("genre")

        print(f"🔧 DEBUG: Extracted genre from slot/entity: {genre}")

        if not genre:
            print("❌ No genre provided in slot/entity")

            # Thử trích xuất genre từ tin nhắn gần nhất
            latest_message = tracker.latest_message.get('text', '')
            extracted_genre = extract_genre_from_message(latest_message)

            if extracted_genre:
                print(f"🎯 Extracted genre from message: {extracted_genre}")
                genre = extracted_genre
            else:
                dispatcher.utter_message(
                    text="What genre of movies are you interested in? \n\nExamples: comedy, action, horror, romance, drama, sci-fi, fantasy, thriller"
                )
                return []

        try:
            conn = get_db_connection()
            if conn is None:
                print("❌ Database connection failed")
                dispatcher.utter_message(text="Sorry, I couldn't connect to the database.")
                return []

            # MAPPING MỞ RỘNG - THÊM NHIỀU TỪ ĐỒNG NGHĨA
            genre_mapping = {
                # Fantasy
                'fantasy': 'fantasy',
                'magic': 'fantasy',
                'magical': 'fantasy',
                'mythical': 'fantasy',
                'wizard': 'fantasy',
                'wizards': 'fantasy',
                'dragon': 'fantasy',
                'dragons': 'fantasy',
                'sorcery': 'fantasy',
                'enchanted': 'fantasy',

                # Sci-fi
                'sci-fi': 'sci-fi',
                'science fiction': 'sci-fi',
                'space': 'sci-fi',
                'future': 'sci-fi',
                'alien': 'sci-fi',
                'robot': 'sci-fi',
                'robots': 'sci-fi',
                'cyberpunk': 'sci-fi',
                'time travel': 'sci-fi',

                # Horror
                'horror': 'horror',
                'scary': 'horror',
                'frightening': 'horror',
                'terrifying': 'horror',
                'spooky': 'horror',
                'haunted': 'horror',
                'ghost': 'horror',
                'zombie': 'horror',

                # Action
                'action': 'action',
                'fight': 'action',
                'fighting': 'action',
                'battle': 'action',
                'war': 'action',
                'adventure': 'action',
                'explosive': 'action',

                # Comedy
                'comedy': 'comedy',
                'funny': 'comedy',
                'hilarious': 'comedy',
                'humorous': 'comedy',
                'comic': 'comedy',
                'laughter': 'comedy',

                # Romance
                'romance': 'romance',
                'love': 'romance',
                'romantic': 'romance',
                'relationship': 'romance',
                'dating': 'romance',

                # Drama
                'drama': 'drama',
                'emotional': 'drama',
                'serious': 'drama',
                'tragic': 'drama',
                'melodrama': 'drama',

                # Thriller
                'thriller': 'thriller',
                'suspense': 'thriller',
                'suspenseful': 'thriller',
                'tense': 'thriller',
                'mystery': 'thriller',

                # Animation
                'animation': 'animation',
                'animated': 'animation',
                'cartoon': 'animation',
                'anime': 'animation',

                # Documentary
                'documentary': 'documentary',
                'documentaries': 'documentary',
                'real life': 'documentary',
            }

            # Tìm db_genre
            db_genre = genre.lower()
            for key, variants in genre_mapping.items():
                if genre.lower() in variants or any(variant in genre.lower() for variant in variants):
                    db_genre = key
                    break

            print(f"🔧 DEBUG: Searching for genre in DB: '{db_genre}' (original: '{genre}')")

            # Query tìm kiếm với nhiều biến thể cho sci-fi
            if db_genre == 'sci-fi':
                query = """
                        SELECT title, genres, vote_average, overview, poster_url
                        FROM movies
                        WHERE LOWER(genres) LIKE LOWER(%s)
                           OR LOWER(genres) LIKE LOWER(%s)
                           OR LOWER(genres) LIKE LOWER(%s)
                           OR LOWER(genres) LIKE LOWER(%s)
                        ORDER BY vote_average DESC LIMIT 8
                    """
                search_patterns = ['%sci-fi%', '%science fiction%', '%scifi%', '%sci fi%']
                cursor = conn.cursor(dictionary=True)
                cursor.execute(query, search_patterns)
            else:
                query = """
                        SELECT title, genres, vote_average, overview, poster_url
                        FROM movies
                        WHERE LOWER(genres) LIKE LOWER(%s)
                        ORDER BY vote_average DESC LIMIT 8
                    """
                cursor = conn.cursor(dictionary=True)
                cursor.execute(query, (f"%{db_genre}%",))

            results = cursor.fetchall()
            cursor.close()
            conn.close()

            print(f"✅ Found {len(results)} movies for genre: '{genre}'")

            # LUÔN LOG FEEDBACK DÙ CÓ KẾT QUẢ HAY KHÔNG
            log_feedback_always(user_message, 'ask_movie_by_genre', genre, has_results=len(results) > 0)

            if len(results) > 0:
                message = f"🎯 Top {genre.capitalize()} Movies:\n\n"

                for i, movie in enumerate(results[:5], 1):
                    message += f"{i}. **{movie['title']}** ⭐ {movie['vote_average']}/10\n"
                    if movie['overview']:
                        overview = movie['overview']
                        if len(overview) > 80:
                            overview = overview[:80] + "..."
                        message += f"   {overview}\n\n"
                    else:
                        message += "   No description available\n\n"

                if len(results) > 5:
                    message += f"📚 *And {len(results) - 5} more {genre} movies...*\n\n"

                message += "💡 *Tip: Want more details on a specific movie? Just ask me about it by name!*"

                print(f"🔧 DEBUG: Sending genre results")
                dispatcher.utter_message(text=message)
            else:
                print(f"❌ No movies found for genre: {genre}")

                # Gợi ý đặc biệt cho sci-fi
                if genre.lower() in ['sci-fi', 'science fiction', 'scifi']:
                    dispatcher.utter_message(
                        text="I couldn't find any sci-fi movies in the database. This might be because:\n\n"
                             "1. The database uses a different format for sci-fi (like 'Science Fiction' with capital letters)\n"
                             "2. There are no sci-fi movies in the current dataset\n"
                             "3. The genre field might not include 'sci-fi'\n\n"
                             "Try asking for: 'fantasy movies' or 'action movies' instead."
                    )
                else:
                    dispatcher.utter_message(
                        text=f"No '{genre}' movies found in our database. Try these popular genres:\n"
                             "• Comedy • Action • Horror • Romance • Drama • Fantasy • Thriller"
                    )

        except Exception as e:
            print(f"❌ Error finding movies by genre: {e}")
            import traceback
            traceback.print_exc()
            dispatcher.utter_message(
                text="Sorry, I encountered an issue while searching. Please try again with a different genre!"
            )

        print("🔧 DEBUG: Running ActionGetMoviesByGenre - END")
        return [SlotSet("genre", genre)]


# Các class Action khác giữ nguyên với một số sửa lỗi nhỏ
class ActionSearchMovie(Action):
    def name(self) -> Text:
        return "action_search_movie"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:

        print("🔧 DEBUG: Running ActionSearchMovie - START")

        # Lấy movie_name từ entities
        movie_name = next(tracker.get_latest_entity_values("movie_name"), None)

        if not movie_name:
            user_message = tracker.latest_message.get('text', '').lower()
            print(f"🔧 DEBUG: Original user message: '{user_message}'")

            search_keywords = ['search for', 'find', 'information about', 'look up', 'movie', 'film', 'show me',
                               'tell me about']

            movie_name = user_message
            for keyword in search_keywords:
                if keyword in movie_name:
                    movie_name = movie_name.replace(keyword, '').strip()
                    movie_name = movie_name.strip('\"\'')
                    break

            print(f"🔧 DEBUG: Extracted movie_name from text: '{movie_name}'")

        if not movie_name or len(movie_name.strip()) < 2:
            dispatcher.utter_message(
                text="Which movie would you like information about? Please tell me the movie name.")
            return []

        movie_name = movie_name.strip()
        print(f"🔧 DEBUG: Final movie_name to search: '{movie_name}'")

        try:
            conn = get_db_connection()
            if conn is None:
                print("❌ Database connection failed")
                dispatcher.utter_message(text="Sorry, I couldn't connect to the database.")
                return []

            # SỬA QUERY: Bỏ cột backdrop_path nếu không có
            query = """
                    SELECT movieId, title, genres, overview, release_date, 
                           runtime, vote_average, vote_count, poster_url
                    FROM movies
                    WHERE title LIKE %s
                       OR title LIKE %s
                       OR title LIKE %s
                    ORDER BY CASE 
                                 WHEN title = %s THEN 1 
                                 WHEN title LIKE %s THEN 2 
                                 ELSE 3 
                                 END, 
                             vote_count DESC LIMIT 5
                    """

            exact_pattern = movie_name
            start_pattern = f"{movie_name}%"
            contain_pattern = f"%{movie_name}%"

            print(f"🔧 DEBUG: Executing query with patterns")
            cursor = conn.cursor(dictionary=True)
            cursor.execute(query, (
                exact_pattern,
                start_pattern,
                contain_pattern,
                exact_pattern,
                start_pattern
            ))
            results = cursor.fetchall()
            cursor.close()
            conn.close()

            print(f"✅ Found {len(results)} movies for search: '{movie_name}'")

            if len(results) > 0:
                if len(results) == 1:
                    movie = results[0]
                    message = f"🎬 **{movie['title']}**\n\n"
                    message += f"⭐ **Rating:** {movie['vote_average']}/10 ({movie['vote_count']} votes)\n"

                    if movie['release_date']:
                        release_year = str(movie['release_date'])[:4]
                        message += f"📅 **Release Year:** {release_year}\n"

                    if movie['runtime']:
                        message += f"🕒 **Runtime:** {movie['runtime']} minutes\n"

                    if movie['genres']:
                        message += f"🎭 **Genres:** {movie['genres']}\n"

                    message += "\n"

                    if movie['overview']:
                        message += f"**Overview:**\n{movie['overview']}\n"
                    else:
                        message += "**Overview:** No description available\n"

                else:
                    message = f"🎭 Found {len(results)} movies matching '{movie_name}':\n\n"

                    for i, movie in enumerate(results, 1):
                        message += f"{i}. **{movie['title']}**\n"
                        message += f"   ⭐ {movie['vote_average']}/10"

                        if movie['release_date']:
                            year = str(movie['release_date'])[:4]
                            message += f" | 📅 {year}"

                        if movie['runtime']:
                            message += f" | 🕒 {movie['runtime']}min"

                        message += f" | {movie['genres']}\n"

                        if movie['overview']:
                            overview = movie['overview']
                            if len(overview) > 100:
                                overview = overview[:100] + "..."
                            message += f"   {overview}\n"

                        message += "\n"

                    message += "💡 *Tip: Be more specific with the movie title for detailed information.*"

                print(f"🔧 DEBUG: Sending search results")
                dispatcher.utter_message(text=message)
            else:
                print(f"❌ No movies found for: {movie_name}")
                suggestions_message = f"No movies found for '{movie_name}' in our system.\n\n"
                suggestions_message += "💡 **Suggestions:**\n"
                suggestions_message += "• Check the spelling\n"
                suggestions_message += "• Try the English title\n"
                suggestions_message += "• Be more specific (include the year)\n"
                suggestions_message += "• Example: 'The Dark Knight 2008'"

                dispatcher.utter_message(text=suggestions_message)

        except Exception as e:
            print(f"❌ Error searching movie: {e}")
            import traceback
            traceback.print_exc()
            dispatcher.utter_message(
                text="Sorry, I encountered an issue while searching for the movie. Please try again with a different movie name."
            )

        print("🔧 DEBUG: Running ActionSearchMovie - END")
        return [SlotSet("movie_name", movie_name)]

class ActionRecommendMovies(Action):
    def name(self) -> Text:
        return "action_recommend_movies"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:

        print("🔧 DEBUG: Running ActionRecommendMovies - START")

        try:
            conn = get_db_connection()
            if conn is None:
                print("❌ Database connection failed")
                dispatcher.utter_message(text="Sorry, I couldn't connect to the database.")
                return []

            query = """
                    SELECT movieId, \
                           title, \
                           genres, \
                           vote_average, \
                           overview,
                           COALESCE(poster_update, poster_url) as poster
                    FROM movies
                    WHERE vote_count > 50
                    ORDER BY vote_average DESC LIMIT 10
                    """

            print("🔧 DEBUG: Executing query...")
            cursor = conn.cursor(dictionary=True)
            cursor.execute(query)
            results = cursor.fetchall()
            cursor.close()
            conn.close()

            print(f"✅ Found {len(results)} recommended movies")

            if len(results) > 0:
                recommendations = random.sample(results, min(3, len(results)))
                message = "🎬 Here are some movie recommendations for you:\n\n"

                for movie in recommendations:
                    message += f"• **{movie['title']}** ⭐ {movie['vote_average']}/10\n"
                    message += f"  Genre: {movie['genres']}\n"
                    if movie['overview']:
                        message += f"  {movie['overview'][:100]}...\n\n"
                    else:
                        message += "  No description available\n\n"

                print(f"🔧 DEBUG: Sending message with {len(recommendations)} recommendations")
                dispatcher.utter_message(text=message)
            else:
                print("❌ No recommendations found")
                dispatcher.utter_message(text="No recommendations available at the moment. Please try again later!")

        except Exception as e:
            print(f"❌ Error recommending movies: {e}")
            import traceback
            traceback.print_exc()
            dispatcher.utter_message(
                text="Sorry, I encountered an issue while finding recommendations. Please try again!")

        print("🔧 DEBUG: Running ActionRecommendMovies - END")
        return []


class ActionGetPopularMovies(Action):
    def name(self) -> Text:
        return "action_get_popular_movies"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:

        print("🔧 DEBUG: Running ActionGetPopularMovies - START")

        try:
            conn = get_db_connection()
            if conn is None:
                print("❌ Database connection failed")
                dispatcher.utter_message(text="Sorry, I couldn't connect to the database.")
                return []

            query = """
                    SELECT title, genres, vote_average, vote_count, overview
                    FROM movies
                    WHERE vote_count > 100
                    ORDER BY vote_count DESC, vote_average DESC LIMIT 8
                    """

            print("🔧 DEBUG: Fetching popular movies...")
            cursor = conn.cursor(dictionary=True)
            cursor.execute(query)
            results = cursor.fetchall()
            cursor.close()
            conn.close()

            print(f"✅ Found {len(results)} popular movies")

            if len(results) > 0:
                message = "🔥 Currently Popular Movies:\n\n"

                for movie in results:
                    message += f"• **{movie['title']}** \n"
                    message += f"  ⭐ {movie['vote_average']}/10 | 👥 {movie['vote_count']} votes\n"
                    message += f"  {movie['genres']}\n\n"

                print(f"🔧 DEBUG: Sending popular movies results")
                dispatcher.utter_message(text=message)
            else:
                print("❌ No popular movies found")
                dispatcher.utter_message(text="No popular movie information available at the moment.")

        except Exception as e:
            print(f"❌ Error getting popular movies: {e}")
            import traceback
            traceback.print_exc()
            dispatcher.utter_message(text="Sorry, I encountered an issue. Please try again!")

        print("🔧 DEBUG: Running ActionGetPopularMovies - END")
        return []


class ActionGetNewMovies(Action):
    def name(self) -> Text:
        return "action_get_new_movies"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:

        print("🔧 DEBUG: Running ActionGetNewMovies - START")

        try:
            conn = get_db_connection()
            if conn is None:
                print("❌ Database connection failed")
                dispatcher.utter_message(text="Sorry, I couldn't connect to the database.")
                return []

            query = """
                    SELECT title, genres, release_date, vote_average, overview
                    FROM movies
                    WHERE release_date IS NOT NULL
                    ORDER BY release_date DESC LIMIT 8
                    """

            print("🔧 DEBUG: Fetching new movies...")
            cursor = conn.cursor(dictionary=True)
            cursor.execute(query)
            results = cursor.fetchall()
            cursor.close()
            conn.close()

            print(f"✅ Found {len(results)} new movies")

            if len(results) > 0:
                message = "🆕 Latest Movies:\n\n"

                for movie in results:
                    year = str(movie['release_date'])[:4] if movie['release_date'] else "N/A"
                    message += f"• **{movie['title']}** ({year})\n"
                    message += f"  ⭐ {movie['vote_average']}/10 | {movie['genres']}\n"
                    if movie['overview']:
                        message += f"  {movie['overview'][:80]}...\n\n"
                    else:
                        message += "  No description available\n\n"

                print(f"🔧 DEBUG: Sending new movies results")
                dispatcher.utter_message(text=message)
            else:
                print("❌ No new movies found")
                dispatcher.utter_message(text="No new movie information available at the moment.")

        except Exception as e:
            print(f"❌ Error getting new movies: {e}")
            import traceback
            traceback.print_exc()
            dispatcher.utter_message(text="Sorry, I encountered an issue. Please try again!")

        print("🔧 DEBUG: Running ActionGetNewMovies - END")
        return []