import sys
import urllib.parse
import xbmc
import xbmcgui
import xbmcplugin
import xbmcaddon
import xbmcvfs
import os
import concurrent.futures
from bs4 import BeautifulSoup
import requests

addon = xbmcaddon.Addon()
addon_path = xbmcvfs.translatePath(addon.getAddonInfo('path'))
lib_path = os.path.join(addon_path, 'resources', 'lib')
sys.path.append(lib_path)

media_path = os.path.join(addon_path, 'resources', 'media')

try:
    from uakino import UakinoProvider
    from tmdb import TMDB
except ImportError:
    from resources.lib.uakino import UakinoProvider
    from resources.lib.tmdb import TMDB

use_tmdb = addon.getSetting('use_tmdb') == 'true'
tmdb_api_key = addon.getSetting('tmdb_api_key') or "341498b39a3f2182283a37885b31f71d"
tmdb_lang = addon.getSetting('tmdb_lang') or 'uk'

provider = UakinoProvider()
tmdb = TMDB(tmdb_api_key, tmdb_lang) if use_tmdb else None

_url = sys.argv[0]
_handle = int(sys.argv[1])
_args = urllib.parse.parse_qs(sys.argv[2][1:])

def get_url(**kwargs):
    return '{0}?{1}'.format(_url, urllib.parse.urlencode(kwargs))

def get_icon_path(name_base):
    svg_path = os.path.join(media_path, f"{name_base}.svg")
    if xbmcvfs.exists(svg_path):
        return svg_path
    png_path = os.path.join(media_path, f"{name_base}.png")
    if xbmcvfs.exists(png_path):
        return png_path
    if 'search' in name_base:
        return 'DefaultAddonSearch.png'
    if 'home' in name_base:
        return 'DefaultHome.png'
    return 'DefaultFolder.png'

def get_hq_poster_from_uakino(url):
    try:
        response = requests.get(url, headers=provider.HEADERS, timeout=5)
        if response.status_code == 200:
            soup = BeautifulSoup(response.text, 'html.parser')
            poster_el = soup.select_one("div.film-poster img")
            if poster_el:
                src = poster_el.get('src')
                if src and not src.startswith('http'):
                    src = provider.MAIN_URL + src if src.startswith("/") else provider.MAIN_URL + "/" + src
                return src
    except:
        pass
    return None

def process_item(item):
    tmdb_found = False
    if tmdb:
        try:
            year = None
            if item.get('year') and str(item['year']).isdigit():
                year = int(item['year'])

            tmdb_movie = tmdb.search_movie(item['title'], year=year)

            if tmdb_movie:
                if tmdb_movie.get('poster_path'):
                    item['poster'] = tmdb.get_poster_url(tmdb_movie['poster_path'])
                    tmdb_found = True
                if tmdb_movie.get('backdrop_path'):
                    item['fanart'] = tmdb.get_fanart_url(tmdb_movie['backdrop_path'])
                if tmdb_movie.get('vote_average'):
                    item['rating'] = tmdb_movie['vote_average']
                if tmdb_movie.get('overview'):
                    item['plot'] = tmdb_movie['overview']
        except:
            pass

    if not tmdb_found:
        hq_poster = get_hq_poster_from_uakino(item['url'])
        if hq_poster:
            item['poster'] = hq_poster

    return item

def list_categories():
    xbmcplugin.setContent(_handle, 'movies')
    li = xbmcgui.ListItem('Пошук')
    icon = get_icon_path('search')
    li.setArt({'icon': icon, 'thumb': icon})
    url = get_url(action='search_input')
    xbmcplugin.addDirectoryItem(handle=_handle, url=url, listitem=li, isFolder=True)
    xbmcplugin.endOfDirectory(_handle)

def list_search_results(query, page=1):
    xbmcplugin.setContent(_handle, 'movies')

    li_search = xbmcgui.ListItem('[COLOR yellow]Новий пошук[/COLOR]')
    icon_search = get_icon_path('search')
    li_search.setArt({'icon': icon_search, 'thumb': icon_search})
    url_search = get_url(action='search_input')
    xbmcplugin.addDirectoryItem(handle=_handle, url=url_search, listitem=li_search, isFolder=True)

    li_home = xbmcgui.ListItem('[COLOR blue]На головну[/COLOR]')
    icon_home = get_icon_path('home')
    li_home.setArt({'icon': icon_home, 'thumb': icon_home})
    url_home = get_url(action='home')
    xbmcplugin.addDirectoryItem(handle=_handle, url=url_home, listitem=li_home, isFolder=True)

    try:
        results, has_next = provider.search(query, page=page)
    except Exception as e:
        xbmcgui.Dialog().notification('Помилка', str(e), xbmcgui.NOTIFICATION_ERROR)
        return

    if not results:
        if page > 1:
             xbmcgui.Dialog().notification('KinoHata', 'Більше результатів немає', xbmcgui.NOTIFICATION_INFO)
        else:
             xbmcgui.Dialog().notification('KinoHata', 'Нічого не знайдено', xbmcgui.NOTIFICATION_INFO)
        xbmcplugin.endOfDirectory(_handle)
        return

    # Паралельна обробка постерів та рейтингів
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
        results = list(executor.map(process_item, results))

    for item in results:
        display_title = item['title']
        info_labels = {'title': item['title'], 'mediatype': 'movie'}

        if item.get('year'):
            try:
                info_labels['year'] = int(item['year'])
                display_title += f" ({item['year']})"
            except: pass

        if item.get('rating'):
            try:
                info_labels['rating'] = float(item['rating'])
                display_title += f" | ★ {item['rating']}"
            except: pass

        if item.get('plot'):
            info_labels['plot'] = item['plot']

        art = {'poster': item['poster'], 'icon': item['poster'], 'thumb': item['poster']}
        if item.get('fanart'):
            art['fanart'] = item['fanart']

        li = xbmcgui.ListItem(display_title)
        li.setArt(art)
        li.setInfo('video', info_labels)

        url = get_url(action='details',
                      url=item['url'],
                      title=item['title'],
                      year=item.get('year', ''))

        xbmcplugin.addDirectoryItem(handle=_handle, url=url, listitem=li, isFolder=True)

    if has_next:
        li = xbmcgui.ListItem('[COLOR green]Далі >>[/COLOR]')
        li.setArt({'icon': 'DefaultIconNext.png'})
        url = get_url(action='search_results', query=query, page=page+1)
        xbmcplugin.addDirectoryItem(handle=_handle, url=url, listitem=li, isFolder=True)

    xbmcplugin.endOfDirectory(_handle)

def show_details(url, title, year):
    details = provider.get_details(url)
    if not details:
        xbmcgui.Dialog().notification('Помилка', 'Не вдалося отримати деталі', xbmcgui.NOTIFICATION_ERROR)
        return

    xbmcplugin.setContent(_handle, 'videos')

    tmdb_fanart = None
    tmdb_poster = None
    tmdb_plot = None
    tmdb_rating = None

    if use_tmdb and tmdb:
         tmdb_movie = tmdb.search_movie(title, year=year)
         if tmdb_movie:
             if tmdb_movie.get('backdrop_path'):
                 tmdb_fanart = tmdb.get_fanart_url(tmdb_movie['backdrop_path'])
             if tmdb_movie.get('poster_path'):
                 tmdb_poster = tmdb.get_poster_url(tmdb_movie['poster_path'])
             if tmdb_movie.get('overview'):
                 tmdb_plot = tmdb_movie['overview']
             if tmdb_movie.get('vote_average'):
                 tmdb_rating = tmdb_movie['vote_average']

    poster = tmdb_poster if tmdb_poster else details['poster']
    fanart = tmdb_fanart if tmdb_fanart else details['poster']
    plot = tmdb_plot if tmdb_plot else details['plot']

    # Використовуємо рейтинг з TMDB, якщо є, інакше з Uakino (який ми парсимо в get_details)
    rating = tmdb_rating if tmdb_rating else (details.get('rating') or None)

    info_labels = {'title': details['title'], 'plot': plot}
    if rating:
        try:
            info_labels['rating'] = float(rating)
        except: pass
    if year:
        try:
            info_labels['year'] = int(year)
        except: pass

    if details['is_series']:
        for ep in details['episodes']:
            li = xbmcgui.ListItem(ep['title'])
            li.setArt({'poster': poster, 'fanart': fanart, 'icon': poster, 'thumb': poster})
            li.setInfo('video', {**info_labels, 'title': ep['title'], 'mediatype': 'episode'})
            li.setProperty('IsPlayable', 'true')
            play_url = get_url(action='play', url=ep['url'])
            xbmcplugin.addDirectoryItem(handle=_handle, url=play_url, listitem=li, isFolder=False)
    else:
        if details['video_url']:
            li = xbmcgui.ListItem(details['title'])
            li.setArt({'poster': poster, 'fanart': fanart, 'icon': poster, 'thumb': poster})
            li.setInfo('video', {**info_labels, 'mediatype': 'movie'})
            li.setProperty('IsPlayable', 'true')
            play_url = get_url(action='play', url=details['video_url'])
            xbmcplugin.addDirectoryItem(handle=_handle, url=play_url, listitem=li, isFolder=False)
        else:
            xbmcgui.Dialog().notification('Помилка', 'Відео не знайдено', xbmcgui.NOTIFICATION_ERROR)

    xbmcplugin.endOfDirectory(_handle)

def play_video(url):
    stream_url = provider.resolve_video_link(url)
    if stream_url:
        play_item = xbmcgui.ListItem(path=stream_url)
        xbmcplugin.setResolvedUrl(_handle, True, listitem=play_item)
    else:
        xbmcgui.Dialog().notification('Помилка', 'Не вдалося отримати посилання', xbmcgui.NOTIFICATION_ERROR)
        xbmcplugin.setResolvedUrl(_handle, False, listitem=xbmcgui.ListItem())

def get_user_input():
    keyboard = xbmc.Keyboard('', 'Введіть назву фільму')
    keyboard.doModal()
    if keyboard.isConfirmed():
        return keyboard.getText()
    return None

def router():
    action = _args.get('action', [None])[0]

    if action == 'search_input':
        query = get_user_input()
        if query:
            list_search_results(query, page=1)
        else:
            xbmcplugin.endOfDirectory(_handle, succeeded=False)

    elif action == 'search_results':
        query = _args.get('query', [None])[0]
        page = int(_args.get('page', ['1'])[0])
        if query:
            list_search_results(query, page=page)

    elif action == 'details':
        url = _args.get('url', [None])[0]
        title = _args.get('title', [None])[0]
        year = _args.get('year', [None])[0]
        if url and title:
            show_details(url, title, year)

    elif action == 'play':
        url = _args.get('url', [None])[0]
        if url:
            play_video(url)

    elif action == 'home':
        list_categories()

    else:
        list_categories()

if __name__ == '__main__':
    router()
