import xbmc
import xbmcgui
import xbmcaddon
import xbmcvfs
import urllib.parse
import os
import sys

from resources.lib.uakino import UakinoProvider
try:
    from tmdb import TMDB
except ImportError:
    from resources.lib.tmdb import TMDB

addon = xbmcaddon.Addon()
addon_path = xbmcvfs.translatePath(addon.getAddonInfo('path'))

class KinoHataWindow(xbmcgui.WindowXML):
    def __init__(self, xmlFilename, fallbackPath, defaultRes, defaultTheme, **kwargs):
        super().__init__(xmlFilename, fallbackPath, defaultRes, defaultTheme)

        self.provider = UakinoProvider()

        use_tmdb = addon.getSetting('use_tmdb') == 'true'
        tmdb_api_key = addon.getSetting('tmdb_api_key') or "341498b39a3f2182283a37885b31f71d"
        tmdb_lang = addon.getSetting('tmdb_lang') or 'uk'
        self.tmdb = TMDB(tmdb_api_key, tmdb_lang) if use_tmdb else None

        self.current_results = []
        self.history_stack = [] # Used to store state for the "Back" button functionality

    def onInit(self):
        # Default control IDs
        self.C_BACKGROUND = 101
        self.C_TITLE = 102
        self.C_PLOT = 103
        self.C_INFO = 104
        self.C_SEARCH_BTN = 200
        self.C_BACK_BTN = 201
        self.C_LIST = 50
        self.C_LOADING = 900

        # Search state
        self.current_query = ""
        self.current_page = 1
        self.has_next = False

        self.setFocusId(self.C_SEARCH_BTN)

        # Load empty state or last state
        if not self.current_results:
            self._update_details_view("KinoHata", "Натисніть «Пошук», щоб знайти фільми та серіали на Uakino.best", "", "")
        else:
            self._populate_list(self.current_results)
            self._update_focus()

    def onClick(self, controlId):
        if controlId == self.C_SEARCH_BTN:
            self._handle_search()
        elif controlId == self.C_BACK_BTN:
            self._handle_back()
        elif controlId == self.C_LIST:
            self._handle_item_click()

    def onFocus(self, controlId):
        if controlId == self.C_LIST:
            self._update_focus()

    def onAction(self, action):
        actionId = action.getId()
        # Handle backspace or ESC as back action
        if actionId in [92, 10]:
            if self.history_stack:
                self._handle_back()
            else:
                self.close()
        # Handle list navigation to trigger fanart updates
        elif actionId in [1, 2, 3, 4, 7]: # Left, Right, Up, Down, Select
            if self.getFocusId() == self.C_LIST:
                 self._update_focus()

    def _show_loading(self, show=True):
        try:
            loading_group = self.getControl(self.C_LOADING)
            loading_group.setVisible(show)
        except: pass

    def _update_details_view(self, title, plot, info_text, background_url=None):
        try:
            self.getControl(self.C_TITLE).setLabel(title or "")
            self.getControl(self.C_PLOT).setText(plot or "")
            self.getControl(self.C_INFO).setLabel(info_text or "")
            if background_url:
                self.getControl(self.C_BACKGROUND).setImage(background_url)
            else:
                 self.getControl(self.C_BACKGROUND).setImage(os.path.join(addon_path, 'resources', 'media', 'DefaultHome.png'))
        except Exception as e:
            xbmc.log(f"KinoHata: Error updating details view: {e}", xbmc.LOGERROR)

    def _update_focus(self):
        try:
            list_control = self.getControl(self.C_LIST)
            selected_item = list_control.getSelectedItem()
            if not selected_item:
                return

            # Retrieve data from item properties
            url = selected_item.getProperty("url")

            # Find the corresponding item in our current_results based on URL
            item_data = next((item for item in self.current_results if item.get('url') == url), None)

            if item_data:
                title = item_data.get('title', '')
                plot = item_data.get('plot', '')
                year = item_data.get('year', '')
                rating = item_data.get('rating', '')
                fanart = item_data.get('fanart') or item_data.get('poster')

                info_parts = []
                if year: info_parts.append(str(year))
                if rating: info_parts.append(f"★ {rating}")
                info_text = " • ".join(info_parts)

                self._update_details_view(title, plot, info_text, fanart)

        except Exception as e:
            xbmc.log(f"KinoHata: Error updating focus: {e}", xbmc.LOGERROR)

    def _populate_list(self, items):
        try:
            list_control = self.getControl(self.C_LIST)
            list_control.reset()
            for item in items:
                li = xbmcgui.ListItem(item['title'])
                poster = item.get('poster') or os.path.join(addon_path, 'resources', 'media', 'DefaultFolder.png')
                li.setArt({'icon': poster, 'thumb': poster})

                # Store extra data as properties
                li.setProperty('url', item.get('url', ''))
                li.setProperty('is_playable', item.get('is_playable', 'false'))
                li.setProperty('is_series', item.get('is_series', 'false'))

                list_control.addItem(li)

            self.current_results = items
        except Exception as e:
            xbmc.log(f"KinoHata: Error populating list: {e}", xbmc.LOGERROR)

    def _handle_search(self):
        keyboard = xbmc.Keyboard('', 'Введіть назву фільму')
        keyboard.doModal()
        if keyboard.isConfirmed():
            query = keyboard.getText()
            if query:
                self._show_loading(True)
                self._do_search(query)
                self._show_loading(False)

    def _do_search(self, query, page=1):
        try:
            results, self.has_next = self.provider.search(query, page=page)

            if not results:
                if page > 1:
                     xbmcgui.Dialog().notification('KinoHata', 'Більше результатів немає', xbmcgui.NOTIFICATION_INFO)
                else:
                     xbmcgui.Dialog().notification('KinoHata', 'Нічого не знайдено', xbmcgui.NOTIFICATION_INFO)
                return

            self.current_query = query
            self.current_page = page

            # Use concurrent execution to speed up metadata fetching, similar to original default.py
            import concurrent.futures

            with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
                enhanced_results = list(executor.map(self._process_item, results))

            for i, item in enumerate(enhanced_results):
                 enhanced_results[i]['is_playable'] = 'false'

            # Add a 'Next Page' item if applicable
            if self.has_next:
                enhanced_results.append({
                    'title': '[COLOR green]Далі >>[/COLOR]',
                    'url': 'next_page',
                    'poster': os.path.join(addon_path, 'resources', 'media', 'DefaultIconNext.png'),
                    'is_playable': 'false',
                    'is_series': 'false',
                    'plot': 'Завантажити наступну сторінку результатів.'
                })

            # Push current state to history if valid and we are on a new search
            if self.current_results and page == 1:
                 self.history_stack.append({'type': 'search_results', 'data': list(self.current_results)})
                 self.getControl(self.C_BACK_BTN).setVisible(True)

            self._populate_list(enhanced_results)
            self.setFocusId(self.C_LIST)
            self._update_focus()

        except Exception as e:
            xbmcgui.Dialog().notification('Помилка', str(e), xbmcgui.NOTIFICATION_ERROR)

    def _process_item(self, item):
        import requests
        from bs4 import BeautifulSoup

        tmdb_found = False
        if self.tmdb:
            try:
                year = None
                if item.get('year') and str(item['year']).isdigit():
                    year = int(item['year'])
                tmdb_movie = self.tmdb.search_movie(item['title'], year=year)
                if tmdb_movie:
                    if tmdb_movie.get('poster_path'):
                        item['poster'] = self.tmdb.get_poster_url(tmdb_movie['poster_path'])
                        tmdb_found = True
                    if tmdb_movie.get('backdrop_path'):
                        item['fanart'] = self.tmdb.get_fanart_url(tmdb_movie['backdrop_path'])
                    if tmdb_movie.get('vote_average'):
                        item['rating'] = tmdb_movie['vote_average']
                    if tmdb_movie.get('overview'):
                        item['plot'] = tmdb_movie['overview']
            except:
                pass

        if not tmdb_found:
            try:
                response = requests.get(item['url'], headers=self.provider.HEADERS, timeout=5)
                if response.status_code == 200:
                    soup = BeautifulSoup(response.text, 'html.parser')
                    poster_el = soup.select_one("div.film-poster img")
                    if poster_el:
                        src = poster_el.get('src')
                        if src and not src.startswith('http'):
                            src = self.provider.MAIN_URL + src if src.startswith("/") else self.provider.MAIN_URL + "/" + src
                        item['poster'] = src
            except:
                pass
        return item

    def _handle_item_click(self):
        list_control = self.getControl(self.C_LIST)
        selected_item = list_control.getSelectedItem()
        if not selected_item: return

        url = selected_item.getProperty("url")
        is_playable = selected_item.getProperty("is_playable") == 'true'
        is_series = selected_item.getProperty("is_series") == 'true'

        if url == 'next_page':
            self._show_loading(True)
            self._do_search(self.current_query, page=self.current_page + 1)
            self._show_loading(False)
        elif is_playable:
            self._play_video(url)
        else:
            # Need to fetch details
            self._show_loading(True)
            self._show_details(url)
            self._show_loading(False)

    def _show_details(self, url):
        details = self.provider.get_details(url)
        if not details:
            xbmcgui.Dialog().notification('Помилка', 'Не вдалося отримати деталі', xbmcgui.NOTIFICATION_ERROR)
            return

        # Save current state before navigating deeper
        self.history_stack.append({'type': 'details', 'data': list(self.current_results)})
        self.getControl(self.C_BACK_BTN).setVisible(True)

        # Enhance with TMDB data if possible
        tmdb_fanart = details.get('poster')
        tmdb_poster = details.get('poster')
        tmdb_plot = details.get('plot')
        tmdb_rating = details.get('rating')

        if self.tmdb:
             tmdb_movie = self.tmdb.search_movie(details['title'])
             if tmdb_movie:
                 if tmdb_movie.get('backdrop_path'):
                     tmdb_fanart = self.tmdb.get_fanart_url(tmdb_movie['backdrop_path'])
                 if tmdb_movie.get('poster_path'):
                     tmdb_poster = self.tmdb.get_poster_url(tmdb_movie['poster_path'])
                 if tmdb_movie.get('overview'):
                     tmdb_plot = tmdb_movie['overview']
                 if tmdb_movie.get('vote_average'):
                     tmdb_rating = tmdb_movie['vote_average']

        # Determine if series or single movie
        new_items = []
        if details['is_series']:
            for ep in details['episodes']:
                new_items.append({
                    'title': ep['title'],
                    'url': ep['url'],
                    'poster': tmdb_poster,
                    'fanart': tmdb_fanart,
                    'plot': tmdb_plot,
                    'rating': tmdb_rating,
                    'is_playable': 'true',
                    'is_series': 'true'
                })
        else:
            if details['video_url']:
                 new_items.append({
                    'title': "Відтворити фільм",
                    'url': details['video_url'],
                    'poster': tmdb_poster,
                    'fanart': tmdb_fanart,
                    'plot': tmdb_plot,
                    'rating': tmdb_rating,
                    'is_playable': 'true',
                    'is_series': 'false'
                })
            else:
                 xbmcgui.Dialog().notification('Помилка', 'Відео не знайдено', xbmcgui.NOTIFICATION_ERROR)
                 self.history_stack.pop() # Revert stack
                 return

        self._populate_list(new_items)
        self.setFocusId(self.C_LIST)
        self._update_focus()

    def _play_video(self, url):
        self._show_loading(True)
        stream_url = self.provider.resolve_video_link(url)
        self._show_loading(False)

        if stream_url:
            player = xbmc.Player()
            player.play(stream_url)
        else:
            xbmcgui.Dialog().notification('Помилка', 'Не вдалося отримати посилання на відео', xbmcgui.NOTIFICATION_ERROR)

    def _handle_back(self):
        if self.history_stack:
            previous_state = self.history_stack.pop()
            self._populate_list(previous_state['data'])
            self.setFocusId(self.C_LIST)
            self._update_focus()

            if not self.history_stack:
                self.getControl(self.C_BACK_BTN).setVisible(False)
        else:
            self.close()

def open_main_window():
    ui = KinoHataWindow("KinoHata-Main.xml", addon_path, "Default", "1080i")
    ui.doModal()
    del ui
