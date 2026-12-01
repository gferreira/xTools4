# menuTitle : ⚡ auto smooth points

from importlib import reload
import xTools4.modules.fontutils
reload(xTools4.modules.fontutils)

from xTools4.modules.fontutils import getGlyphs2
from xTools4.modules.glyphutils import setSmoothPoints
from xTools4.modules.messages import noFontOpen, noGlyphSelected, showMessage

# TODO: read global settings
messageMode = 1
verbose = True

def autoSmoothPoints(font):

    if not font:
        if verbose:
            showMessage(noFontOpen, messageMode)
        return

    selectedGlyphs = getGlyphs2(font, glyphNames=False, template=False)

    if not len(selectedGlyphs):
        if verbose:
            showMessage(noGlyphSelected, messageMode)
        return

    if verbose:
        print("automatically setting smooth points...\n")

    for glyph in selectedGlyphs:
        if verbose:
            print(f"\tsetting smooth points in {glyph.name}...")

        glyph.prepareUndo('setting smooth points')
        setSmoothPoints(glyph)
        glyph.changed()
        glyph.performUndo()

    font.changed()

    print('\n...done.\n')


if __name__ == '__main__':

    autoSmoothPoints(CurrentFont())

