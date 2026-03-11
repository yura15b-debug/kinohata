import re
import requests
from bs4 import BeautifulSoup
import urllib.parse
import time
import json
from difflib import SequenceMatcher

class UakinoProvider:
    MAIN_URL = "https://uakino.best"
    HEADERS = {
        'User-Agent': "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
        'Referer': "https://uakino.best/",
        'Origin': "https://uakino.best",
        'X-Requested-With': 'XMLHttpRequest'
    }

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(self.HEADERS)

    def _fix_url(self, url):
        if not url:
            return ""
        if url.startswith("//"):
            return "https:" + url
        if not url.startswith("http"):
            return self.MAIN_URL + url if url.startswith("/") else self.MAIN_URL + "/" + url
        return url

    def _sort_results(self, results, query):
        if not query or not results:
            return results
        q = query.lower().strip()
        exact_match = []
        starts_with = []
        contains = []
        others = []
        for item in results:
            title = item['title'].lower()
            clean_title = re.sub(r'\s*\(\d{4}\).*', '', title).strip()
            if clean_title == q:
                exact_match.append(item)
            elif title.startswith(q):
                starts_with.append(item)
            elif q in title:
                contains.append(item)
            else:
                others.append(item)
        return exact_match + starts_with + contains + others

    def search(self, query, page=1):
        """
        Шукає фільми за запитом. Підтримує "Назва Рік".
        """
        # Спробуємо витягнути рік з запиту (наприклад "Матриця 1999")
        search_year = None
        match_year = re.search(r'\b(19|20)\d{2}\b', query)

        real_query = query
        if match_year:
            # Якщо рік в кінці або на початку, відокремимо його
            possible_year = match_year.group(0)
            # Перевіримо, чи це не частина назви (наприклад "2012")
            # Але для покращення пошуку, краще прибрати рік з text query
            search_year = possible_year
            real_query = query.replace(search_year, "").strip()

        url = self.MAIN_URL + "/index.php?do=search"

        data = {
            "do": "search",
            "subaction": "search",
            "story": real_query, # Шукаємо без року
            "search_start": page,
            "full_search": "0",
            "result_from": (page - 1) * 10 + 1,
            "titleonly": "3",
            "sortby": "date",
            "resorder": "desc",
            "showposts": "0",
            "catlist[]": "0"
        }

        if page > 1:
            data["from_page"] = page - 1
        else:
            data["from_page"] = 0

        try:
            if page > 1:
                 self.session.headers.update({'Referer': self.MAIN_URL + '/index.php?do=search'})

            response = self.session.post(url, data=data, timeout=20)
            response.raise_for_status()

            soup = BeautifulSoup(response.text, 'html.parser')

            results = []
            items = soup.select("div.movie-item.short-item")

            for item in items:
                link_el = item.select_one("a.movie-title, a.full-movie")
                if not link_el:
                    continue

                href = link_el.get('href')
                if not href:
                    continue

                title = link_el.text.strip()

                img_el = item.select_one("div.movie-img img")
                poster = ""
                if img_el:
                    src = img_el.get('src') or img_el.get('data-src')
                    poster = self._fix_url(src)

                year = ""
                rating = ""

                year_el = item.select_one(".year, .movie-date, .date, .full-date")
                if year_el:
                    year = year_el.text.strip()
                if not year:
                    text_content = item.text
                    year_match = re.search(r'\b(19|20)\d{2}\b', text_content)
                    if year_match:
                        year = year_match.group(0)

                # Якщо ми шукаємо з роком, фільтруємо результати
                if search_year and year and search_year != year:
                    continue

                rating_el = item.select_one(".current-rating, .rating-value, .imdb-rating, .solorate")
                if rating_el:
                    rating = rating_el.text.strip()

                results.append({
                    'title': title,
                    'url': href,
                    'poster': poster,
                    'year': year,
                    'rating': rating
                })

            # Якщо ми фільтрували по року, сортування за релевантністю вже менш важливе, але хай буде
            results = self._sort_results(results, real_query)

            has_next = False
            # Логіка навігації
            navigation = soup.select_one(".navigation, .pagi-nav")
            if navigation:
                next_links = navigation.select("a")
                if next_links:
                    has_next = True
                active_span = navigation.select_one("span.nav_ext, span.active")
                if active_span and active_span.find_next_sibling("a"):
                     has_next = True

            # Якщо ми відфільтрували багато результатів по року, на сторінці може лишитись мало записів.
            # Але це не означає, що далі нічого немає.
            # Тому орієнтуємось на оригінальну кількість items.
            if len(items) >= 10:
                has_next = True

            return results, has_next

        except Exception as e:
            print(f"Error parsing search results: {e}")
            return [], False

    def get_details(self, url):
        try:
            response = self.session.get(url, timeout=20)
            response.raise_for_status()
            soup = BeautifulSoup(response.text, 'html.parser')

            title_el = soup.select_one("h1 span.solototle")
            title = title_el.text.strip() if title_el else "Unknown"

            poster_el = soup.select_one("div.film-poster img")
            poster = self._fix_url(poster_el.get('src') if poster_el else "")

            # Спробуємо знайти рейтинг на сторінці (часто він там точніший)
            rating = ""
            rating_el = soup.select_one(".current-rating, .rating-value, .solorate")
            if rating_el:
                rating = rating_el.text.strip()

            plot_el = soup.select_one("div[itemprop=description]")
            plot = plot_el.text.strip() if plot_el else ""

            news_id = None
            try:
                last_segment = url.rstrip('/').split('/')[-1]
                news_id = last_segment.split('-')[0]
                if not news_id.isdigit():
                    news_id = None
            except:
                pass

            episodes = []
            is_series = False

            if news_id:
                ajax_url = f"{self.MAIN_URL}/engine/ajax/playlists.php"
                params = {
                    "news_id": news_id,
                    "xfield": "playlist",
                    "time": int(time.time())
                }
                headers = {
                    "Referer": self.MAIN_URL,
                    "X-Requested-With": "XMLHttpRequest"
                }

                try:
                    pl_resp = self.session.get(ajax_url, params=params, headers=headers, timeout=10)
                    pl_data = pl_resp.json()

                    if pl_data.get('success'):
                        pl_soup = BeautifulSoup(pl_data.get('response'), 'html.parser')
                        for li in pl_soup.select("li"):
                            name = li.text.strip()
                            file_url = li.get('data-file')
                            if file_url:
                                episodes.append({
                                    'title': name,
                                    'url': self._fix_url(file_url),
                                    'is_series': True
                                })

                        if episodes:
                            is_series = True
                except Exception as e:
                    print(f"Error fetching playlist: {e}")

            video_url = ""
            if not is_series:
                iframe = soup.select_one("iframe#pre")
                if iframe:
                    src = iframe.get('src') or iframe.get('data-src')
                    if src:
                        video_url = self._fix_url(src)

            return {
                'title': title,
                'poster': poster,
                'plot': plot,
                'rating': rating, # Додали рейтинг
                'is_series': is_series,
                'episodes': episodes,
                'video_url': video_url
            }

        except Exception as e:
            print(f"Error getting details: {e}")
            return None

    def resolve_video_link(self, url):
        if url.endswith('.mp4') or url.endswith('.mkv') or '.m3u8' in url:
            return url

        try:
            response = self.session.get(url, headers={"Referer": self.MAIN_URL}, timeout=20)
            text = response.text

            match = re.search(r'file\s*:\s*["\']([^"\']+?)["\']', text)
            if match:
                m3u_link = match.group(1)
                return m3u_link

        except Exception as e:
            print(f"Error resolving link: {e}")

        return url
