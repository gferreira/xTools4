import os
from fontParts.world import OpenFont, RGlyph
from fontPens.digestPointPen import DigestPointPen
from defcon.pens.transformPointPen import TransformPointPen
from defcon.objects.component import _defaultTransformation
from fontTools.designspaceLib import DesignSpaceDocument
from xTools4.modules.glyphutils import decomposeGlyph


colorComponentsDifferent = 1.00, 0.30, 0.00, 0.35
colorComponentsEqual     = 1.00, 0.70, 0.00, 0.35
colorContoursDifferent   = None
colorContoursEqual       = 0.00, 0.65, 1.00, 0.35
colorWarning             = 1.00, 0.00, 0.00, 0.65

tempEditModeKey = 'com.xTools4.tempEdit.mode'

# ----------------------
# glyph-level validation
# ----------------------

def getSegmentTypes(glyph):
    '''
    Get a flat representation of all contour segments in a glyph, and their type.

    Returns:
        A list of 1-letter strings representing contour segments.

    WARNING: This form of representation does not account for off-curve points!

    '''
    segments = []
    for ci, c in enumerate(glyph):
        for si, s in enumerate(c.segments):
            if s.type == 'curve':
                segmentType = 'C' # cubic
            elif s.type == 'qcurve':
                segmentType = 'Q' # quadratic
            else:
                segmentType = 'L' # straight
            segments.append(segmentType)
    return segments

def getPointTypes(glyph):
    '''
    Get a flat representation of all points in a glyph, and their type.

    Returns:
        A list of strings with the type of each point: either `line`, `curve`, `qcurve`, or `offcurve`.

    '''
    isDefcon = hasattr(glyph, 'representationFactories')

    if isDefcon:
        return [p.segmentType for c in glyph for p in c]
    else:
        return [p.type for c in glyph for p in c.points]

def getNestingLevels(g, levels=0, verbose=True):
    if g.components:
        levels += 1
        for c in g.components:
            if c.baseGlyph not in g.font:
                if verbose:
                    print(f'ERROR in "{g.name}": glyph {c.baseGlyph} not in font')
                continue
            baseGlyph = g.font[c.baseGlyph]
            levels = getNestingLevels(baseGlyph, levels)
    return levels

# compatibility

def checkAnchorsCompatible(g1, g2):
    '''
    Check if the anchors in two glyphs match.

    - same number of anchors
    - same anchor names
    - same anchor order

    Returns: `True` or `False`.

    '''
    anchors1 = [a.name for a in g1.anchors]
    anchors2 = [a.name for a in g2.anchors]
    return anchors1 == anchors2

def checkComponentsCompatible(g1, g2):
    '''
    Check if the components in two glyphs match.

    - same number of components
    - same component names
    - same component order

    Returns: `True` or `False`.

    '''
    if not len(g1.components) or not len(g2.components):
        return True
    components1 = [c.baseGlyph for c in g1.components]
    components2 = [c.baseGlyph for c in g2.components]
    return components1 == components2

def checkContoursCompatible(g1, g2):
    '''
    Check if the contours in two glyphs match.

    - same number of contours
    - same number of segments
    - same segment types
    - same number of points (implied)

    Returns: `True` or `False`.

    TO-DO: rewrite with DigestPointStructurePen
    http://doc.robofont.com/documentation/tutorials/using-pens/#digestpointstructurepen

    '''
    if len(g1) != len(g2):
        return False
    # segments1 = getSegmentTypes(g1)
    # segments2 = getSegmentTypes(g2)
    # return segments1 == segments2
    points1 = getPointTypes(g1)
    points2 = getPointTypes(g2)
    return points1 == points2

# equality

def checkEqualContours(g1, g2):
    '''
    Check if the contours in two glyphs are equal.

    - compatible points AND
    - same point positions

    Returns: `True` or `False`.

    '''
    if not len(g1) or not len(g2):
        return False

    pen1 = DigestPointPen()
    g1.drawPoints(pen1)
    pts1 = pen1.getDigest()

    pen2 = DigestPointPen()
    g2.drawPoints(pen2)
    pts2 = pen2.getDigest()

    return pts1 == pts2

def checkEqualComponents(g1, g2):
    if not len(g1.components) or not len(g2.components):
        return False

    _g1 = decomposeGlyph(g1)
    _g2 = decomposeGlyph(g2)

    return checkEqualContours(_g1, _g2)

def checkEqualAnchors(g1, g2):
    '''
    Check if the anchors in two glyphs are equal.

    - compatible anchors AND
    - same anchor positions

    Returns: `True` or `False`.

    '''
    if not len(g1.anchors) or not len(g2.anchors):
        return False

    anchors1 = [(a.name, (a.x, a.y)) for a in g1.anchors]
    anchors2 = [(a.name, (a.x, a.y)) for a in g2.anchors]

    return anchors1 == anchors2

def checkEqualWidth(g1, g2):
    '''
    Check if the width of two glyphs are equal.

    Returns: `True` or `False`.

    '''
    return g1.width == g2.width

def checkEqualMarginLeft(g1, g2, roundToInt=True, angled=True):
    '''
    Check if the left margin of two glyphs are equal.

    Returns: `True` or `False`.

    '''
    if not g1.bounds and not g2.bounds:
        return True
    elif not g1.bounds or not g2.bounds:
        return False

    leftMargin1 = g1.angledLeftMargin if angled else g1.leftMargin
    leftMargin2 = g2.angledLeftMargin if angled else g2.leftMargin

    if roundToInt:
        return round(leftMargin1) == round(leftMargin2)
    else:
        return leftMargin1 == leftMargin2

def checkEqualMarginRight(g1, g2, roundToInt=True, angled=True):
    '''
    Check if the right margin of two glyphs are equal.

    Returns: `True` or `False`.

    '''
    if not g1.bounds and not g2.bounds:
        return True
    elif not g1.bounds or not g2.bounds:
        return False

    rightMargin1 = g1.angledRightMargin if angled else g1.rightMargin
    rightMargin2 = g2.angledRightMargin if angled else g2.rightMargin

    if roundToInt:
        return round(rightMargin1) == round(rightMargin2)
    else:
        return rightMargin1 == rightMargin2

def checkEqualUnicodes(g1, g2):
    '''
    Check if the unicode(s) of two glyphs are equal.

    Returns: `True` or `False`.

    '''
    return g1.unicodes == g2.unicodes

# checkers

def validateGlyph(g1, g2, options):
    '''
    Check if two glyphs match.

    Returns:
        A dictionary of glyph attribute names and `True` or `False` results.

    DEPRECATED: use checkCompatibility and/or checkEquality instead.

    '''
    results = {}
    if options['width']:
        results['width']          = checkEqualWidth(g1, g2)
    if options['points']:
        results['points']         = checkContoursCompatible(g1, g2)
        results['pointPositions'] = checkEqualContours(g1, g2)
    if options['components']:
        results['components']     = checkComponentsCompatible(g1, g2)
    if options['anchors']:
        results['anchors']        = checkAnchorsCompatible(g1, g2)
    if options['unicodes']:
        results['unicodes']       = checkEqualUnicodes(g1, g2)
    return results

def checkGlyph(g1, g2):
    # DEPRECATED: use checkCompatibility and/or checkEquality instead.
    return {
        'width'          : checkEqualWidth(g1, g2),
        'points'         : checkContoursCompatible(g1, g2),
        'pointPositions' : checkEqualContours(g1, g2),
        'components'     : checkComponentsCompatible(g1, g2),
        'anchors'        : checkAnchorsCompatible(g1, g2),
        'unicodes'       : checkEqualUnicodes(g1, g2),
    }

def checkCompatibility(g1, g2):
    return {
        'points'     : checkContoursCompatible(g1, g2),
        'components' : checkComponentsCompatible(g1, g2),
        'anchors'    : checkAnchorsCompatible(g1, g2),
    }

def checkEquality(g1, g2):
    return {
        'width'      : checkEqualWidth(g1, g2),
        'left'       : checkEqualMarginLeft(g1, g2),
        'right'      : checkEqualMarginRight(g1, g2),
        'points'     : checkEqualContours(g1, g2),
        'components' : checkEqualComponents(g1, g2),
        'anchors'    : checkEqualAnchors(g1, g2),
        'unicodes'   : checkEqualUnicodes(g1, g2),
    }

def assignValidationGroup(g1, g2):

    checkResults = {
        'compatibility' : checkCompatibility(g1, g2),
        'equality'      : checkEquality(g1, g2),
    }

    validationGroup = None

    # glyphs with components
    if g1.components:
        levels = getNestingLevels(g1)
        # warning: nested components or mixed contour/components
        if levels > 1 or len(g1.contours):
            validationGroup = 'warning'
        else:
            # components equal to default
            if all(checkResults['compatibility']) and checkResults['equality']['components']:
                # width equal to default
                if g1.width == g2.width:
                    validationGroup = 'componentsEqual'
                # width different from default
                else:
                    validationGroup = 'componentsDifferent'
            # components different from default
            else:
                validationGroup = 'componentsDifferent'
    else:
        # contours equal to default
        if checkResults['compatibility']['points'] and checkResults['equality']['points']:
            # width equal to default
            if g1.width == g2.width:
                validationGroup = 'contoursEqual'
            # width different from default
            else:
                validationGroup = 'contoursDifferent'
        else:
            # empty glyphs
            if not len(g2) and not len(g1):
                # width equal to default
                if g1.width == g2.width:
                    validationGroup = 'contoursEqual'
                # width different from default
                else:
                    validationGroup = 'contoursDifferent'
            # contours different from default
            else:
                validationGroup = 'contoursDifferent'

    return validationGroup

# sparsification

def sparsifySource(font, referenceFont):
    # collect required base glyphs

    for glyphName in font.glyphOrder:
        if glyphName not in referenceFont:
            continue
        glyph = font[glyphName]
        referenceGlyph = referenceFont[glyphName]
        validationGroup = assignValidationGroup(glyph, referenceGlyph)

        if validationGroup in ['contoursEqual', 'componentsEqual']:
            # don't delete glyph if it’s used in composite glyphs
            del font[glyphName]

    font.changed()

def desparsifySource(font, referenceFont):
    for glyphName in referenceFont.glyphOrder:
        if glyphName in font:
            continue
        font[glyphName] = referenceFont[glyphName]
    font.changed()

# ---------------------
# font-level validation
# ---------------------

def validateFont(f1, f2, options, indent=0):
    '''
    Check if the *glyphs* in two fonts match.

    TO-DO: add checks for font-level data?

      - font dimensions
      - vertical metrics
      - kerning groups
      - kerning pairs/values

    Returns:
        A string with a report of all differences found.

    '''
    txt = f"{'\t'*indent}validating '{f1.info.familyName} {f1.info.styleName}'...\n\n"
    for gName in f1.glyphOrder:
        if gName not in f1:
            continue
        if gName not in f2:
            txt += f"{'\t'*(indent+1)}{gName}:\n"
            txt += f"{'\t'*(indent+1)}- glyph not in font\n"
            txt += '\n'
            continue
        checks = validateGlyph(f1[gName], f2[gName], options)
        if 'pointPositions' in checks:
            del checks['pointPositions']
        if not all(checks.values()):
            txt += f'\t{gName}:\n'
            for check, result in checks.items():
                if result is False:
                    txt += f"{'\t'*(indent+1)}- {check} not matching\n"
            txt += '\n'

    return txt

def validateFonts(targetFonts, sourceFont, options, indent=1):
    '''
    Batch check if all fonts in `targetFonts` match the ones in sourceFont.

    Returns:
        A string with a report of all differences found in all fonts.

    '''
    txt = ''
    for targetFont in targetFonts:
        txt += validateFont(targetFont, sourceFont, options, indent=1)
    return txt

def validateFont2(f1, f2, width=True, points=True, components=True, anchors=True, unicodes=True):
    '''
    Check if the *glyphs* in two fonts match.

    Returns:
        A dict with check results for each glyph in the target font.

    '''
    results = {}
    for gName in f1.glyphOrder:
        if gName not in g1 or gName not in f2:
            continue
        checks = validateGlyph(f1[gName], f2[gName])
        results[gName] = {}
        for check, result in checks.items():
            results[gName][check] = result
    return results

def validateFonts2(targetFonts, sourceFont, width=True, points=True, components=True, anchors=True, unicodes=True):
    '''
    Check if the *glyphs* in target fonts match with glyphs in a reference font.

    Returns:
        A dict with check results for each glyph in each target font.

    '''
    results = {}
    for targetFont in targetFonts:
        fileName = os.path.splitext(os.path.split(targetFont.path)[-1])[0]
        results[fileName] = validateFont2(targetFont, sourceFont, width=width, points=points, components=components, anchors=anchors, unicodes=unicodes)
    return results

def applyValidationColors(font, defaultFont, colors=None, glyphNames=None):

    if colors is None:
        colors = {
            'componentsDifferent' : colorComponentsDifferent,
            'componentsEqual'     : colorComponentsEqual,
            'contoursEqual'       : colorContoursEqual,
            'contoursDifferent'   : colorContoursDifferent,
            'warning'             : colorWarning,
        }

    if glyphNames is None:
        glyphNames = font.glyphOrder

    for glyphName in glyphNames:
        currentGlyph = font[glyphName]
        currentGlyph.markColor = None

        # get default glyph from temp glyph
        if currentGlyph.lib.get(tempEditModeKey) == 'glyphs':
            defaultGlyphName = glyphName[:glyphName.rfind('.')]
        else:
            defaultGlyphName = glyphName

        if defaultGlyphName not in defaultFont:
            continue

        defaultGlyph = defaultFont[defaultGlyphName]

        validationGroup = assignValidationGroup(currentGlyph, defaultGlyph)
        currentGlyph.markColor = colors[validationGroup]

    font.changed()

def findUnwantedQuadraticOffCurvePoints(font, mark=False):
    '''
    Scans all glyphs in a quadratic font searching for segments with 1 or 3 or more off-curve points.

    '''
    print('searching for unwanted off-curve points...\n')

    foundGlyphs = []
    for glyph in font:
        for contour in glyph.contours:
            for segment in contour.segments:
                if len(segment) in [1, 3]:
                    continue
                if glyph.name not in foundGlyphs:
                    print(f'\t{glyph.name}')
                    foundGlyphs.append(glyph.name)
                print(f'\t\tsegment #{segment.index} has {len(segment)-1} off-curve point{"s" if len(segment)-1 !=1 else ""}')
        if glyph.name in foundGlyphs:
            print()

    if mark:
        for glyphName in foundGlyphs:
            font[glyphName].markColor = 1, 0, 0, 0.35

    if not foundGlyphs:
        print('\tno problems found.\n')

    print('...done.\n')

def findUnwantedQuadraticOffCurvePointsInGlyph(glyph):

    print(f'checking glyph {glyph.name}:\n')
    for contour in glyph.contours:
        for segment in contour.segments:
            if len(segment) in [1, 3]:
                continue
            print(f'- segment #{segment.index} has {len(segment)-1} off-curve point{"s" if len(segment)-1 !=1 else ""}')
    print('\n...done.\n')

# ----------------------
# designspace validation
# ----------------------

def validateDesignspace(designspacePath, locations=True, mappings=True, instances=True):

    doc = DesignSpaceDocument()
    doc.read(designspacePath)

    if locations:
        locations   = []
        sourceNames = []
        print('validating source locations...\n')
        for src in doc.sources:
            if src.location not in locations:
                locations.append(src.location)
                sourceNames.append(src.styleName)
            else:
                for i, loc in enumerate(locations):
                    if src.location == loc:
                        print(f'duplicated location: {src.styleName} ({sourceNames[i]})')
                        # print(src.location)
                print()
        print('...done!\n')

    if mappings:
        expandAxes = {}
        print('validating mapping locations...\n')
        axes = { axis.tag: axis for axis in doc.axes }
        for mapping in doc.axisMappings:
            for axisName, value in mapping.outputLocation.items():
                axis = axes[axisName]
                if not axis.minimum <= value <= axis.maximum:
                    if axisName not in expandAxes:
                        expandAxes[axisName] = []
                    expandAxes[axisName].append(value)

        for axisName, values in expandAxes.items():
            print(f'{axisName}:')
            if min(values) < axes[axisName].minimum:
                print(f'\t- {min(values)} ({axes[axisName].minimum})')
            if max(values) > axes[axisName].maximum:
                print(f'\t+ {max(values)} ({axes[axisName].maximum})')
            print()

        print('...done!\n')

    if instances:
        expandAxes = {}
        print('validating instance locations...\n')
        axes = { axis.tag: axis for axis in doc.axes }
        for instance in doc.instances:
            for axisName, value in instance.location.items():
                axis = axes[axisName]
                if not axis.minimum <= value <= axis.maximum:
                    if axisName not in expandAxes:
                        expandAxes[axisName] = []
                    expandAxes[axisName].append(value)

        for axisName, values in expandAxes.items():
            print(f'{axisName}:')
            if min(values) < axes[axisName].minimum:
                print(f'\t- {min(values)} ({axes[axisName].minimum})')
            if max(values) > axes[axisName].maximum:
                print(f'\t+ {max(values)} ({axes[axisName].maximum})')
            print()

        print('...done!\n')


