from sklearn.metrics.pairwise import cosine_similarity
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.cluster import MiniBatchKMeans
from flask import Flask, request, jsonify, render_template
import pandas as pd
import logging
import ast

app = Flask(__name__)
logging.basicConfig(level=logging.DEBUG)

movies = pd.read_csv('C:/Users/lequo/Downloads/movies_metadata.csv', na_values=['missing_values'], low_memory=False)

movies['overview'] = movies['overview'].fillna('')
movies['title'] = movies['title'].fillna('')
movies['genres'] = movies['genres'].fillna('[]').apply(
    lambda x: ' '.join([g['name'] for g in ast.literal_eval(x) if isinstance(g, dict)]) if x.strip() else ''
)

movies['combined_features'] = movies['title'] + " " + movies['genres'] + " " + movies['overview']
movies = movies[movies['combined_features'].str.strip() != '']

logging.info(f"Number of movies after preprocessing: {movies.shape[0]}")

tfidf = TfidfVectorizer(stop_words='english')
tfidf_matrix = tfidf.fit_transform(movies['combined_features'])

logging.info(f"TF-IDF Matrix shape: {tfidf_matrix.shape}")

kmeans = MiniBatchKMeans(n_clusters=8, random_state=42)
kmeans.fit(tfidf_matrix)
movies['cluster'] = kmeans.labels_

def get_similar_movies(query, tfidf_matrix, tfidf, movies_df, top_n=10):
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

    recommendations = [{
        'title': cluster_movies.iloc[i]['title'],
        'overview': cluster_movies.iloc[i]['overview'],
        'similarity_score': f"{cosine_similarities[i]:.2f}"
    } for i in similar_indices if cosine_similarities[i] > 0]

    return recommendations

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/recommend', methods=['POST'])
def recommend_movies():
    query = request.form['query']
    if not query.strip():
        return jsonify({'error': 'Query cannot be empty.'})

    recommendations = get_similar_movies(query, tfidf_matrix, tfidf, movies)
    if recommendations:
        return jsonify({'recommendations': recommendations})
    else:
        return jsonify({'recommendations': [], 'message': 'No similar movies found for your query.'})

if __name__ == '__main__':
    app.run(debug=True)
