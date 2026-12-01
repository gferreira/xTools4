# menuTitle : ⚡ convert to quadratic

from importlib import reload
import xTools4.modules.fontutils
reload(xTools4.modules.fontutils)

from xTools4.modules.fontutils import getGlyphs2
from xTools4.modules.messages import noFontOpen, noGlyphSelected, showMessage

# TODO: read global settings
messageMode = 1
verbose = True

def convertSelectedGlyphsToQuadratic(font):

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
        print("converting glyphs to quadratic...\n")

    for glyph in selectedGlyphs:
        if verbose:
            print(f"\tconverting {glyph.name} to quadratic...")

        glyph.prepareUndo('convert to quadratic')
        glyph.convertToQuadratic()
        glyph.changed()
        glyph.performUndo()

    font.changed()

    print('\n...done.\n')


if __name__ == '__main__':

    convertSelectedGlyphsToQuadratic(CurrentFont())
