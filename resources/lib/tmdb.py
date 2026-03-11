import requests

class TMDB:
    def __init__(self, api_key, lang='uk'):
        self.api_key = api_key
        self.lang = lang
        self.base_url = "https://api.themoviedb.org/3"
        self.image_base_url = "https://image.tmdb.org/t/p/"

    def search_movie(self, title, year=None):
        """
        Шукає фільм на TMDB.
        """
        if not self.api_key:
            return None

        params = {
            'api_key': self.api_key,
            'language': self.lang,
            'query': title,
        }
        if year:
            params['year'] = year

        try:
            response = requests.get(f"{self.base_url}/search/movie", params=params, timeout=10)
            response.raise_for_status()
            data = response.json()

            if data.get('results'):
                # Зазвичай перший результат найбільш релевантний
                return data['results'][0]

        except Exception as e:
            print(f"TMDB search error: {e}")

        return None

    def get_movie_details(self, tmdb_id):
        """
        Отримує деталі фільму за його TMDB ID.
        """
        if not self.api_key or not tmdb_id:
            return None

        params = {
            'api_key': self.api_key,
            'language': self.lang,
        }

        try:
            response = requests.get(f"{self.base_url}/movie/{tmdb_id}", params=params, timeout=10)
            response.raise_for_status()
            return response.json()

        except Exception as e:
            print(f"TMDB details error: {e}")

        return None

    def get_poster_url(self, path, size='w500'):
        """
        Повертає повний URL постера.
        Розміри: w92, w154, w185, w342, w500, w780, original
        """
        if not path:
            return ""
        return f"{self.image_base_url}{size}{path}"

    def get_fanart_url(self, path, size='original'):
        """
        Повертає повний URL фанарта (фону).
        Розміри: w300, w780, w1280, original
        """
        if not path:
            return ""
        return f"{self.image_base_url}{size}{path}"
