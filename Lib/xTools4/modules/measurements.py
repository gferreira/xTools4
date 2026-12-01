from importlib import reload
import xTools4.modules.linkPoints2
reload(xTools4.modules.linkPoints2)

import os, glob, shutil, math
from collections import Counter
from fontTools.agl import UV2AGL
from fontParts.world import RFont, OpenFont
from xTools4.modules.linkPoints2 import *


tempEditModeKey = 'com.xTools4.tempEdit.mode'


def permille(value, unitsPerEm):
    '''Converts a value in font units to a permille value (thousands of em).'''
    return round(value * 1000 / unitsPerEm)


class FontMeasurements:
    '''
    M = FontMeasurements()
    M.read(jsonPath)
    M.measure(f)

    # print all measurements
    M.print()

    print(M.definitions)
    print(M.values)

    '''

    def __init__(self, definitions=[]):
        self.definitions = definitions
        self.values = {}

    def read(self, jsonPath):
        M = readMeasurements(jsonPath)
        self.definitions = []
        for name, attrs in M['font'].items():
            try:
                pt1 = int(attrs['point 1'])
            except:
                pt1 = attrs['point 1']
            try:
                pt2 = int(attrs['point 2'])
            except:
                pt2 = attrs['point 2']
            self.definitions.append((name, attrs['direction'], attrs['glyph 1'], pt1, attrs['glyph 2'], pt2, attrs.get('parent'), attrs.get('description')))

    def measure(self, font, roundToInt=True, absolute=False):
        for d in self.definitions:
            M = Measurement(*d)
            self.values[M.name] = M.measure(font, roundToInt=roundToInt, absolute=absolute)

    def print(self):
        for k, v in self.values.items():
            print(k, v)

    @property
    def valuesClean(self):
        # clear all 'None' values (not valid in font libs)
        values = self.values.copy()
        for k, v in self.values.items():
            if v is None:
                del values[k]
        return values


class GlyphMeasurements:
    '''
    M = GlyphMeasurements(font, glyphName)
    M.read(jsonPath)
    M.measure(g)

    print(M.definitions)
    print(M.values)

    '''

    def __init__(self, font, glyphName, definitions=[]):
        self.font        = font
        self.glyphName   = glyphName
        self.definitions = definitions
        self.values      = []

    def read(self, jsonPath):
        M = readMeasurements(jsonPath)

        measurements = M['glyphs'].get(self.glyphName)
        if not measurements:
            print('no measurements for glyph!')
            return

        self.definitions = []
        for key, attrs in measurements.items():
            parts = key.split()
            if len(parts) == 2:
                pt1, pt2 = parts
            else:
                continue

            try:
                pt1 = int(pt1)
            except:
                pass
            try:
                pt2 = int(pt2)
            except:
                pass

            self.definitions.append((attrs['name'], attrs['direction'], self.glyphName, pt1, self.glyphName, pt2))

    def measure(self, glyph=None, roundToInt=True, absolute=False):

        for d in self.definitions:
            if glyph is not None:
                d = list(d)
                d[2] = d[4] = glyph.name

            M = Measurement(*d)
            self.values.append(M.measure(self.font, roundToInt=roundToInt, absolute=absolute))


class Measurement:

    '''
    M = Measurement('XTRA', 'x', 'H', 10, 'H', 9)
    print(M.measure(font))

    '''

    font = None

    def __init__(self, name, direction, glyphName1, pointIndex1, glyphName2, pointIndex2, parent=None, description=None):
        self.name        = name
        self.direction   = direction
        self.glyphName1  = glyphName1
        self.pointIndex1 = pointIndex1
        self.glyphName2  = glyphName2
        self.pointIndex2 = pointIndex2
        self.parent      = parent

    @property
    def fontIsDefcon(self):
        return hasattr(self.font, 'representationFactories')

    @property
    def glyph1(self):
        if self.font:
            if self.glyphName1 and self.glyphName1 in self.font:
                return self.font[self.glyphName1]

    @property
    def glyph2(self):
        if self.font:
            if self.glyphName2 and self.glyphName2 in self.font:
                return self.font[self.glyphName2]

    @property
    def point1(self):
        if self.glyph1 is not None:
            try:
                return getPointAtIndex(self.glyph1, int(self.pointIndex1), isDefcon=self.fontIsDefcon)
            except:
                return getAnchorPoint(self.font, self.pointIndex1)

    @property
    def point2(self):
        if self.glyph2 is not None:
            try:
                return getPointAtIndex(self.glyph2, int(self.pointIndex2), isDefcon=self.fontIsDefcon)
            except:
                return getAnchorPoint(self.font, self.pointIndex2)

    def measure(self, font, roundToInt=True, absolute=False, verbose=False, italicCorrection=True):

        self.font = font

        if verbose:
            print(f'measuring {self.font}...')
            print(f'\tglyph 1   : {self.glyphName1} {self.glyph1}')
            print(f'\tpoint 1   : {self.pointIndex1} {self.point1}')
            print(f'\tglyph 2   : {self.glyphName2}  {self.glyph2}')
            print(f'\tpoint 2   : {self.pointIndex2} {self.point2}')
            print(f'\tdirection : {self.direction}')

        if self.font is None:
            return

        if self.point1 is None or self.point2 is None:
            return

        x1, y1 = self.point1.x, self.point1.y
        x2, y2 = self.point2.x, self.point2.y

        if italicCorrection:
            angle  = font.info.italicAngle
            offset = font.lib.get('com.typemytype.robofont.italicSlantOffset') or 0
            if angle or offset:
                x1, y1 = offsetAngledPoint((x1, y1), angle, offset)
                x2, y2 = offsetAngledPoint((x2, y2), angle, offset)

        if self.direction == 'x':
            d = x2 - x1

        elif self.direction == 'y':
            d = y2 - y1

        else:
            d = sqrt((x2 - x1)**2 + (y2 - y1)**2)

        if absolute:
            d = abs(d)

        if roundToInt:
            d = round(d)

        if verbose:
            print(f'\tdistance : {d}')
            print('...done.\n')

        return d


#-------------------
# measurement tools
#-------------------

def extractMeasurements(ufos, measurementsPath, parametricAxes):
    sources = {}
    print('extracting measurements from UFO sources...')
    for ufoPath in sorted(ufos):
        fontName = os.path.splitext(os.path.split(ufoPath)[-1])[0]
        styleName = '_'.join(fontName.split('_')[1:])
        f = OpenFont(ufoPath, showInterface=False)
        print(f'\tmeasuring {fontName}...')
        M = FontMeasurements()
        M.read(measurementsPath)
        M.measure(f)
        sources[styleName] = { k: permille(v, f.info.unitsPerEm) for k, v in M.values.items() if k in parametricAxes }
    print('...done!\n')
    return sources

def renameGlyphMeasurements(measurementsPath, glyphNames, renameDict):

    measurements = readMeasurements(measurementsPath)

    print(f"renaming glyph measurements...\n")

    for glyphName in glyphNames:
        print(f"\trenaming measurements in /{glyphName}...")
        if glyphName not in measurements['glyphs']:
            continue

        glyphMeasurements = {}
        for ID, m in measurements['glyphs'][glyphName].items():
            if m['name'] in renameDict:
                newName = renameDict[m['name']]
                print(f"\t\trenaming {m['name']} to {newName}...")
                glyphMeasurements[ID] = {
                    'name'      : newName,
                    'direction' : m['direction'],
                }
            else:
                glyphMeasurements[ID] = m

        measurements['glyphs'][glyphName] = glyphMeasurements
        print()

    print('\tsaving measurements...')
    with open(measurementsPath, 'w', encoding='utf-8') as f:
        json.dump(measurements, f, indent=2)

    print('...done.')

def setSourceNamesFromMeasurements(sourcesFolder, familyName, measurementsPath, preflight=True, ignoreTags=[], infoFamilyName=None, shortFileNames=True):

    ### expects semi-correct source names -- ex: FamilyName_AXISmin.ufo

    allSources = glob.glob(f'{sourcesFolder}/*.ufo')

    if not infoFamilyName:
        infoFamilyName = familyName

    allSourceNames = []
    for sourcePath in sorted(allSources):
        fileName = os.path.splitext(os.path.split(sourcePath)[-1])[0]
        if shortFileNames:
            fileName = fileName.split('_')[-1]

        tag = fileName[:4]

        # set family name
        f = OpenFont(sourcePath, showInterface=False)
        if f.info.familyName != infoFamilyName:
            print(f'family name: {f.info.familyName} --> {infoFamilyName}' )
            if not preflight:
                f.info.familyName = infoFamilyName

        # measure source
        if tag not in ignoreTags:
            m = FontMeasurements()
            m.read(measurementsPath)
            m.measure(f)
            newValue = m.values[tag]
            newValue1000 = round(newValue * 1000 / f.info.unitsPerEm)

        # exception: get tag value from file name
        else:
            newValue = newValue1000 = fileName[4:]

        # set style name
        newStyleName = f'{tag}{newValue1000}'
        allSourceNames.append(newStyleName)
        if newStyleName != f.info.styleName:
            print(f'updating style name:\n\t{f.info.styleName} --> {newStyleName}\n' )
            if not preflight:
                f.info.styleName = newStyleName

        # rename UFO file
        newSourceName = f'{newStyleName}.ufo'
        if not shortFileNames:
            newSourceName = f"{familyName.replace(' ', '-')}_{newSourceName}"

        newSourcePath = os.path.join(sourcesFolder, newSourceName)
        if not preflight:
            f.save()
        f.close()

        if sourcePath != newSourcePath:
            print(f'updating file name:\n\t{os.path.split(sourcePath)[-1]} --> {newSourceName}\n' )
            if not preflight:
                shutil.move(sourcePath, newSourcePath)

    # find duplicate styles
    duplicates = [k for k, v in Counter(allSourceNames).items() if v > 1]
    print('duplicate style names:')
    print(duplicates)

def copyFontMeasurements(measurementsPathSrc, measurementsPathDst, measurementNames):
    measurementsSrc = readMeasurements(measurementsPathSrc)
    measurementsDst = readMeasurements(measurementsPathDst)

    print('copying font-level measurements...')
    # copy font-level measurements
    for measurementName in measurementNames:
        print(f'\tcopying {measurementName}...')
        measurementsDst['font'][measurementName] = measurementsSrc['font'][measurementName]

    print('\tsaving measurements...')
    with open(measurementsPathDst, 'w', encoding='utf-8') as f:
        json.dump(measurementsDst, f, indent=2)

    print('...done.\n')

def copyGlyphMeasurements(measurementsPathSrc, measurementsPathDst, glyphNames):
    measurementsSrc = readMeasurements(measurementsPathSrc)
    measurementsDst = readMeasurements(measurementsPathDst)

    print('copying glyph-level measurements...')
    for glyphName in glyphNames:
        print(f'\tcopying {glyphName}...')
        if glyphName not in measurementsSrc['glyphs']:
            continue
        measurementsDst['glyphs'][glyphName] = measurementsSrc['glyphs'][glyphName]

    print('\tsaving measurements...')
    with open(measurementsPathDst, 'w', encoding='utf-8') as f:
        json.dump(measurementsDst, f, indent=2)

    print('...done.\n')

def convertMeasurementIndexesToIDs(font, measurements):

    _measurements = measurements.copy()

    # convert font-level measurements

    for measurementName, fontMeasurement in _measurements['font'].items():
        glyph1, point1 = fontMeasurement['glyph 1'], fontMeasurement['point 1']
        glyph2, point2 = fontMeasurement['glyph 2'], fontMeasurement['point 2']

        try:
            point1 = int(point1)
            g1 = font[glyph1]
            pointCount1 = sum(len(c.points) for c in g1)
            if point1 == -1 or point1 > pointCount1:
                pass
            else:
                pt1 = getPointAtIndex(g1, point1)
                id1 = pt1.identifier if pt1.identifier else pt1.getIdentifier()
                fontMeasurement['point 1'] = id1
        except:
            pass

        try:
            point2 = int(point2)
            g2 = font[glyph2]
            pointCount2 = sum(len(c.points) for c in g2)
            if point2 == -1 or point2 > pointCount2:
                pass
            else:
                pt2 = getPointAtIndex(g2, point2)
                id2 = pt2.identifier if pt2.identifier else pt2.getIdentifier()
                fontMeasurement['point 2'] = id2
        except:
            pass

    # convert glyph-level measurements

    for glyphName, glyphMeasurements in _measurements['glyphs'].items():

        glyph = font[glyphName]
        pointCount = sum(len(c.points) for c in glyph)
        _glyphMeasurements = {}

        for glyphMeasurementKey, glyphMeasurement in glyphMeasurements.items():
            point1, point2 = glyphMeasurementKey.split()

            try:
                point1 = int(point1)
                if point1 == -1 or point1 > pointCount:
                    pass
                else:
                    pt1 = getPointAtIndex(glyph, point1)
                    id1 = pt1.identifier if pt1.identifier else pt1.getIdentifier()
                    point1 = id1
            except:
                pass

            try:
                point2 = int(point2)
                if point2 == -1 or point2 > pointCount:
                    pass
                else:
                    pt2 = getPointAtIndex(glyph, point2)
                    id2 = pt2.identifier if pt2.identifier else pt2.getIdentifier()
                    point2 = id2
            except:
                pass

            _glyphMeasurementKey = f'{point1} {point2}'
            _glyphMeasurements[_glyphMeasurementKey] = glyphMeasurement

        _measurements['glyphs'][glyphName] = _glyphMeasurements

    # done!

    return _measurements

def convertMeasurementIDsToIndexes(font, measurements):

    _measurements = measurements.copy()

    # convert font-level measurements

    for measurementName, fontMeasurement in _measurements['font'].items():
        glyph1, point1 = fontMeasurement['glyph 1'], fontMeasurement['point 1']
        glyph2, point2 = fontMeasurement['glyph 2'], fontMeasurement['point 2']

        g1 = font[glyph1]
        pointCount1 = sum(len(c) for c in g1)

        try:
            if int(point1) == -1 or int(point1) > pointCount1:
                pass
        except:
            if len(point1) > 1:
                pt1 = getPointFromID(g1, point1)
                pt1_index = getIndexForPoint(g1, pt1)
                fontMeasurement['point 1'] = pt1_index

        g2  = font[glyph2]
        pointCount2 = sum(len(c) for c in g2)

        try:
            if int(point2) == -1 or int(point2) > pointCount2:
                pass
        except:
            if len(point2) > 1:
                pt2 = getPointFromID(g2, point2)
                pt2_index = getIndexForPoint(g2, pt2)
                fontMeasurement['point 2'] = pt2_index

    # convert glyph-level measurements

    for glyphName, glyphMeasurements in _measurements['glyphs'].items():

        glyph = font[glyphName]
        _glyphMeasurements = {}

        for glyphMeasurementKey, glyphMeasurement in glyphMeasurements.items():
            point1, point2 = glyphMeasurementKey.split()

            try:
                if int(point1) == -1 or int(point1) > pointCount1:
                    pass
            except:
                if len(point1) > 1:
                    pt1 = getPointFromID(glyph, point1)
                    pt1_index = getIndexForPoint(glyph, pt1)
                    point1 = pt1_index

            try:
                if int(point2) == -1 or int(point2) > pointCount2:
                    pass
            except:
                if len(point2) > 1:
                    pt2 = getPointFromID(glyph, point2)
                    pt2_index = getIndexForPoint(glyph, pt2)
                    point2 = pt2_index

            if point1 is None or point2 is None:
                print(glyphMeasurementKey, '->', point1, point2)

            _glyphMeasurementKey = f'{point1} {point2}'
            _glyphMeasurements[_glyphMeasurementKey] = glyphMeasurement

        _measurements['glyphs'][glyphName] = _glyphMeasurements

    # done!

    return _measurements

def transferGlyphMeasurements(glyphMeasurements, srcGlyph, dstGlyph):
    '''Transfer glyph measurements from one source to another based on matching point positions.'''

    _glyphMeasurements = {}

    for ID, m in glyphMeasurements.items():
        pointIndexes = ID.split()

        for i, ptIndex in enumerate(pointIndexes):
            try:
                ptIndex = int(ptIndex)
                if ptIndex in [-1, 99]: # HACK! write better logic
                    continue
                pt = getPointAtIndex(srcGlyph, ptIndex)
                n = 0
                for c in dstGlyph.contours:
                    for p in c.points:
                        if p.x == pt.x and p.y == pt.y:
                            pointIndexes[i] = n
                        n += 1
            except:
                pass

        _glyphMeasurements[f'{pointIndexes[0]} {pointIndexes[1]}'] = m

    return _glyphMeasurements

def calculateDeltaValues(glyph1, glyph2):

    deltaPoints = 0
    countPoints = 0
    for ci, c in enumerate(glyph1.contours):
        for pi, p in enumerate(c.points):
            p1 = glyph1.contours[ci].points[pi]
            p2 = glyph2.contours[ci].points[pi]
            deltaX = p2.x - p1.x
            deltaY = p2.y - p1.y
            deltaPoints += math.hypot(deltaX, deltaY)
            countPoints += 1
    valuePoints = deltaPoints  / countPoints if countPoints else 0

    deltaAnchors = 0
    countAnchors = 0
    for ai, a in enumerate(glyph1.anchors):
        a1 = glyph1.anchors[ai]
        a2 = glyph2.anchors[ai]
        deltaX = a2.x - a1.x
        deltaY = a2.y - a1.y
        deltaAnchors += math.hypot(deltaX, deltaY)
        countAnchors += 1
    valueAnchors = deltaAnchors / countAnchors if countAnchors else 0

    deltaComponents = 0
    countComponents = 0
    for ai, a in enumerate(glyph1.components):
        a1 = glyph1.components[ai]
        a2 = glyph2.components[ai]
        deltaX = a2.offset[0] - a1.offset[0]
        deltaY = a2.offset[1] - a1.offset[1]
        deltaComponents += math.hypot(deltaX, deltaY)
        countComponents += 1
    valueComponents = deltaComponents / countComponents if countComponents else 0

    valueWidth = glyph2.width - glyph1.width

    valueTotal = (deltaPoints + deltaAnchors + deltaComponents + abs(valueWidth)) / (countPoints + countAnchors + countComponents + 1)

    return {
        'points'     : valuePoints,
        'anchors'    : valueAnchors,
        'components' : valueComponents,
        'width'      : valueWidth,
        'total'      : valueTotal,
    }

def makeTuningGlyph(glyph1, glyph2, defaultGlyph): # matchingPoints

    tuningGlyph = defaultGlyph.copy()

    if tuningGlyph.components:
        if len(glyph1.components) == len(glyph2.components) == len(tuningGlyph.components):
            for i, c in enumerate(tuningGlyph.components):
                if len(glyph1.components) == len(glyph2.components):
                    c1 = glyph1.components[i]
                    c2 = glyph2.components[i]
                    deltaX = c2.offset[0] - c1.offset[0]
                    deltaY = c2.offset[1] - c1.offset[1]
                    c.offset = c.offset[0] + deltaX, c.offset[1] + deltaY

    else:
        # for mp1, mp2 in matchingPoints:
        #     ci1, pi1 = mp1
        #     ci2, pi2 = mp2
        #     p1 = glyph1.contours[ci1].points[pi1]
        #     p2 = glyph2.contours[ci2].points[pi2]

        for ci, c1 in enumerate(glyph1.contours):
            for pi, p1 in enumerate(c1.points):
                p2 = glyph2.contours[ci].points[pi]
                deltaX = p2.x - p1.x
                deltaY = p2.y - p1.y
                pt = tuningGlyph.contours[ci].points[pi]
                pt.x += deltaX
                pt.y += deltaY

    tuningGlyph.width += (glyph2.width - glyph1.width)

    return tuningGlyph

def getMatchingPoints(glyph1, glyph2):
    matchingPoints = []
    for ci1, c1 in enumerate(glyph1.contours):
        for pi1, p1 in enumerate(c1.points):
            # find matching reference point
            for ci2, c2 in enumerate(glyph2.contours):
                for pi2, p2 in enumerate(c2.points):
                    if p1.x == p2.x and p1.y == p2.y:
                        matchingPoints.append(((ci1, pi1), (ci2, pi2)))
    return matchingPoints



