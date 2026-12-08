import os
from pathlib import Path
from panda3d.core import Filename, TextNode

BACKGROUND=(.043,.055,.049,1)
PANEL=(.075,.091,.080,1)
SURFACE=(.12,.145,.125,1)
HOVER=(.18,.215,.185,1)
TEXT=(.93,.94,.89,1)
MUTED=(.61,.66,.60,1)
ACCENT=(.73,.81,.60,1)
GOLD=(.79,.66,.43,1)
LINE=(.23,.27,.23,1)


def load_fonts(loader):
    folder=Path(os.environ.get('WINDIR',r'C:\Windows'))/'Fonts'
    result={}
    for key,name in [('body','segoeui.ttf'),('heading','seguisb.ttf'),('display','georgia.ttf')]:
        path=folder/name
        if path.is_file():
            font=loader.loadFont(Filename.fromOsSpecific(str(path.resolve())).getFullpath(),okMissing=True)
            if font:
                font.setPixelsPerUnit(64)
                result[key]=font
    if 'body' in result:
        TextNode.setDefaultFont(result['body'])
    return result
