import sys
import xbmc
import xbmcgui
import xbmcplugin
import xbmcaddon
import xbmcvfs
import os

addon = xbmcaddon.Addon()
addon_path = xbmcvfs.translatePath(addon.getAddonInfo('path'))
lib_path = os.path.join(addon_path, 'resources', 'lib')
sys.path.append(lib_path)

try:
    from gui import open_main_window
except ImportError:
    from resources.lib.gui import open_main_window

if __name__ == '__main__':
    open_main_window()
