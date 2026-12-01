from importlib import reload
import xTools4.modules.accents
reload(xTools4.modules.accents)
import xTools4.modules.measurements
reload(xTools4.modules.measurements)
import xTools4.modules.xprojectLib
reload(xTools4.modules.xprojectLib)
import xTools4.modules.blendsPreview
reload(xTools4.modules.blendsPreview)
import xTools4.modules.glyphMemeProofer
reload(xTools4.modules.glyphMemeProofer)
import xTools4.modules.tuningPreview
reload(xTools4.modules.tuningPreview)
import xTools4.modules.glyphSetProofer
reload(xTools4.modules.glyphSetProofer)

import os, glob, json, shutil, time, datetime
import subprocess
from functools import cached_property
from xml.etree.ElementTree import parse
from fontTools.designspaceLib import DesignSpaceDocument, AxisDescriptor, SourceDescriptor, InstanceDescriptor, AxisMappingDescriptor
from fontTools.subset import Subsetter
from fontTools.ttLib import TTFont
from defcon import Font
from mojo.roboFont import OpenFont, RGlyph
from mojo.smartSet import readSmartSets
from glyphConstruction import ParseGlyphConstructionListFromString
from ufoProcessor.ufoOperator import UFOOperator
from xTools4.modules.measurements import *
from xTools4.modules.normalization import cleanupSources, normalizeSources
from xTools4.modules.validation import validateDesignspace, validateFonts
from xTools4.modules.ttx import ttf2ttx, ttx2ttf
from xTools4.modules.glyphMemeProofer import GlyphMemeProofer
from xTools4.modules.glyphSetProofer import GlyphSetProofer
from xTools4.modules.blendsPreview import BlendsPreview, getEffectiveLocation, instantiateGlyph
from xTools4.modules.tuningPreview import TuningPreview
from xTools4.modules.accents import buildAccentedGlyphs
from xTools4.modules.xprojectLib import *


class xProject:
    '''
    A base object to control the source files of a parametric avar2 variable font.

    '''

    verbose = True
    '''Enable/disable console output.'''

    def __init__(self, folder, familyName):
        self.baseFolder = folder
        self.familyName = familyName

    #----------
    # SETTINGS
    #----------

    settingsFile = 'xproject.json'
    '''The name of the project settings file.'''

    @property
    def settingsPath(self):
        '''Returns the full path of the settings file.'''
        return os.path.join(self.baseFolder, self.settingsFile)

    # designspace

    @property
    def designspaceFile(self):
        '''Returns the name of the designspace file.'''
        return f"{self.familyName.replace(' ', '') }.designspace"

    @property
    def designspacePath(self):
        '''Returns the full path of the designspace file.'''
        return os.path.join(self.sourcesFolder, self.designspaceFile)

    designspace = None
    '''Returns a fontTools designspace object (after building).'''

    # parametric sources

    parametricAxes = []
    '''A list of parametric axes as 4-letter tags.'''

    parametricAxesNames = {
        'GRAD' : 'Grade',
        'XTSP' : 'Spacing',
    }
    '''A dict with custom parametric axis names (values) for 4-letter tags (keys).'''

    useLongAxisNames = False
    '''A toggle to switch between short names (tags) and long names for parametric axes.'''

    parametricAxesHidden = True
    '''A switch to make parametric axes hidden (or not).'''

    sourcesFolderName = 'Sources'
    '''The name of the sources folder.'''

    shortSourceNames = False

    @property
    def sourcesFolder(self):
        '''Returns the full path of the sources folder.'''
        folder = os.path.join(self.baseFolder, self.sourcesFolderName)
        return folder

    @cached_property
    def sourcesPaths(self):
        '''Returns a list with the full paths of all parametric UFO sources.'''
        return glob.glob(f'{self.sourcesFolder}/*.ufo')

    @property
    def sources(self):
        '''Returns a dict of tuning locations (keys) and their UFO sources (values).'''
        return { os.path.splitext(os.path.split(ufo)[-1])[0] : ufo for ufo in self.sourcesPaths }

    # default

    defaultName = 'wght400'
    '''The name of the default source.'''

    @property
    def defaultSourcePath(self):
        '''Returns the full path of the default source.'''
        fileName = f'{self.defaultName}.ufo'
        if not self.shortSourceNames:
            fileName = f'{self.defaultName}.ufo'
            fileName = f"{self.familyName.replace(' ', '')}_{fileName}"
        return os.path.join(self.sourcesFolder, fileName)

    @property
    def defaultLocation(self):
        '''Returns the parametric location of the default source.'''
        if not self.measurementsDefault:
            return

        # get parametric measurements
        L = {}
        for tag in self.parametricAxes:
            if tag in self.measurementsDefault.values:
                name = self.getAxisName(tag)
                L[name] = permille(self.measurementsDefault.values[tag], self.defaultFont.info.unitsPerEm)

        # add tuning axes
        if self.tuning:
            for styleName, axis in self.tuningAxes.items():
                axisName = styleName if self.useLongAxisNames else axis.tag
                L[axisName] = axis.default

        return L

    @cached_property
    def defaultFont(self):
        '''Returns an RFont object of the default font (cached).'''
        return OpenFont(self.defaultSourcePath, showInterface=False)

    # measurements

    measurementsFile = 'measurements.json'
    '''The name of the measurements file.'''

    @property
    def measurementsPath(self):
        '''Returns the full path of the measurements file.'''
        return os.path.join(self.sourcesFolder, self.measurementsFile)

    @cached_property
    def measurements(self):
        '''Returns the imported measurements as a dictionary.'''
        if self.measurementsPath is None or not os.path.exists(self.measurementsPath):
            return {}
        else:
            return readMeasurements(self.measurementsPath)

    @cached_property
    def measurementsDefault(self):
        '''Returns a dictionary with measurements of the default source.'''
        if not os.path.exists(self.measurementsPath):
            return
        measurements = FontMeasurements()
        measurements.read(self.measurementsPath)
        measurements.measure(self.defaultFont)
        return measurements

    # smart sets

    @property
    def smartSetsFile(self):
        '''Returns the name of the smart sets file.'''
        return self.designspaceFile.replace('.designspace', '.roboFontSets')

    @property
    def smartSetsPath(self):
        '''Returns the full path of the smart sets file.'''
        return os.path.join(self.sourcesFolder, self.smartSetsFile)

    @cached_property
    def smartSets(self):
        '''Returns the imported smart sets as a two-level dictionary (cases > groups).'''
        smartSetsRaw = readSmartSets(self.smartSetsPath, useAsDefault=False, font=None)

        smartSets = {}
        for smartGroup in smartSetsRaw:
            smartSets[smartGroup.name] = {}
            if smartGroup.groups:
                for smartSet in smartGroup.groups:
                    smartSets[smartGroup.name][smartSet.name] = smartSet.glyphNames
            else:
                smartSets[smartGroup.name] = smartGroup.glyphNames

        return smartSets

    # glyph construction

    @property
    def glyphConstructionsFile(self):
        '''Returns the name of the glyph construction file.'''
        return self.designspaceFile.replace('.designspace', '.glyphConstruction')

    @property
    def glyphConstructionsPath(self):
        '''Returns the full path of the glyph construction file.'''
        return os.path.join(self.sourcesFolder, self.glyphConstructionsFile)

    @cached_property
    def glyphConstructionsRaw(self):
        '''Returns the raw glyph construction source.'''
        with open(self.glyphConstructionsPath, 'r') as f:
            constructionsRaw = f.read()
        return constructionsRaw

    @property
    def glyphConstructions(self):
        '''Returns the project’s glyph constructions as a dictionary.'''
        constructions = ParseGlyphConstructionListFromString(self.glyphConstructionsRaw)
        return { c.split('=')[0].strip() : c.strip() for c in constructions if len(c) }

    # blending

    blendsFile = 'blends.json'
    '''The name of the blends file.'''

    @property
    def blendsPath(self):
        '''Returns the full path of the blends file.'''
        return os.path.join(self.sourcesFolder, self.blendsFile)

    @property
    def blendedAxes(self):
        '''Returns the imported blended axes as a dictionary.'''

        if not os.path.exists(self.blendsPath):
            return {}

        with open(self.blendsPath, 'r', encoding='utf-8') as f:
            blendsData = json.load(f)

        return blendsData['axes']

    @property
    def blendedSources(self):
        '''Returns the imported blended sources as a dictionary.'''

        if not os.path.exists(self.blendsPath):
            return {}

        with open(self.blendsPath, 'r', encoding='utf-8') as f:
            blendsData = json.load(f)

        return blendsData['sources']

    # tuning

    tuning = False
    '''Enable/disable tuning (optional, disabled by default).'''

    tuningLevels = [1, 2, 3] # 1: duovars / 2: trivars / 3: quadvars
    '''The level(s) of tuning to include in the designspace.'''

    tuningSourcesFolderName = 'tuning'
    '''The name of the tuning folder.'''

    tuningAxesHidden = True
    '''A switch to make tuning axes hidden (or not).'''

    @property
    def tuningSourcesFolder(self):
        '''Returns the full path of the tuning sources subfolder.'''
        return os.path.join(self.sourcesFolder, self.tuningSourcesFolderName)

    @property
    def tuningSourcesPaths(self):
        '''Returns a list with the full paths of all tuning UFO sources.'''
        return glob.glob(f'{self.tuningSourcesFolder}/*.ufo')

    @property
    def tuningSources(self):
        '''Returns a dict of tuning locations (keys) and their UFO sources (values).'''
        return { os.path.splitext(os.path.split(ufo)[-1])[0] : ufo for ufo in self.tuningSourcesPaths }

    @property
    def tuningAxes(self):
        '''A dict of blended location names (keys) and tuning axes (values).'''
        
        tuningAxes = {}

        for i, styleName in enumerate(sorted(self.tuningSources)):
            ufo = self.tuningSources[styleName]

            styleNameParts = styleName.split('_')
            if len(styleNameParts) not in self.tuningLevels:
                continue

            axisTag = f'TN{i:02}'

            a = AxisDescriptor()
            a.name    = axisTag if not self.useLongAxisNames else styleName
            a.tag     = axisTag
            a.minimum = 0
            a.maximum = 100
            a.default = 0
            a.hidden  = self.tuningAxesHidden
            tuningAxes[styleName] = a

        return tuningAxes

    # reference

    referenceSourcesFolderName = 'reference'
    '''The name of the reference folder.'''

    @property
    def referenceSourcesFolder(self):
        '''Returns the full path of the reference sources subfolder.'''
        return os.path.join(self.sourcesFolder, self.referenceSourcesFolderName)

    @property
    def referenceSourcesPaths(self):
        '''Returns a list with the full paths of all reference UFO sources.'''
        return { os.path.splitext(os.path.split(f)[-1])[0]: f for f in glob.glob(f'{self.referenceSourcesFolder}/*.ufo')}

    @property
    def referenceMeasurementsPath(self):
        '''Returns the full path of the measurements file for reference sources.'''
        return os.path.join(self.referenceSourcesFolder, self.measurementsFile)

    @property
    def referenceBlendsPath(self):
        '''Returns the full path of the blends file for reference sources.'''
        return os.path.join(self.referenceSourcesFolder, self.blendsFile)

    @property
    def referenceFontName(self):
        '''The name of the reference font file.'''
        return os.path.split(self.varFontFile)[-1]

    @property
    def referenceFontPath(self):
        '''Returns the full path of the reference variable font file.'''
        return os.path.join(self.referenceSourcesFolder, self.referenceFontName)

    # instances

    instancesFolderName = 'instances'
    '''The name of the instances folder.'''

    @property
    def instancesFolder(self):
        '''Returns the full path of the UFO instances folder.'''
        return os.path.join(self.sourcesFolder, self.instancesFolderName)

    # variable fonts

    fontsFolderName = 'Fonts'
    '''The name of the fonts folder.'''

    @property
    def fontsFolder(self):
        '''Returns the full path of the binary fonts folder.'''
        return os.path.join(self.baseFolder, self.fontsFolderName)

    @property
    def varFontFile(self):
        '''Returns the name of the variable font file.'''
        return self.designspaceFile.replace('.designspace', '.ttf')

    @property
    def varFontPath(self):
        '''Returns the full path of the variable font file.'''
        return os.path.join(self.fontsFolder, self.varFontFile)

    # proofs

    proofsFolderName = 'Proofs'
    '''The name of the proofs folder.'''

    @property
    def proofsFolder(self):
        '''Returns the full path of the proofs folder.'''
        return os.path.join(self.baseFolder, self.proofsFolderName)

    #---------
    # METHODS
    #---------

    def setSourceNamesFromMeasurements(self, preflight=False, ignoreTags=['wght']):
        '''Set source names from the actual measurement value in each source.'''
        setSourceNamesFromMeasurements(
                self.sourcesFolder,
                self.familyName,
                self.measurementsPath,
                preflight=preflight,
                ignoreTags=ignoreTags,
                shortFileNames=self.shortSourceNames
        )

    def updateGlyphsFromDefault(self, glyphNames, oldDefaultPath, parametric=True, tuning=False, reference=False, preflight=False):
        '''Update default glyphs in all sources.'''
        ufoPaths = self.collectSources(parametric=parametric, tuning=tuning, reference=reference)

        batchUpdateGlyphsFromDefault(glyphNames, ufoPaths, self.defaultSourcePath, oldDefaultPath, preflight=preflight)

    def buildCompositeGlyphs(self, glyphNames,  parametric=True, tuning=False, reference=False, preflight=False):
        '''Build composite glyphs from glyph constructions.'''

        ufoPaths = self.collectSources(parametric=parametric, tuning=tuning, reference=reference)

        print('building composite glyphs:\n')

        for ufoPath in ufoPaths:
            f = OpenFont(ufoPath, showInterface=False)
            print(f'\tbuilding glyphs in {os.path.split(ufoPath)[-1]}...')
            buildAccentedGlyphs(f, glyphNames, self.glyphConstructionsRaw, clear=True, verbose=True, indentLevel=2, autoUnicodes=False)
            if not preflight:
                print(f'\tsaving {os.path.split(ufoPath)[-1]}...')
                f.save()
            f.close()
            print()

        print('...done!\n')

    def splitSources(self, srcName, dstName, glyphNames, preflight=True):
        '''Split new parametric sources from existing sources.'''
        print('splitting parametric sources...\n')

        for srcPath in self.sourcesPaths:
            srcFileName = os.path.split(srcPath)[-1]
            if srcName in srcFileName:
                # get source font
                srcFont = OpenFont(srcPath, showInterface=False)
                # make dest font
                dstFileName = srcFileName.replace(srcName, dstName)
                print(f'\tcreating {dstFileName} from {srcFileName}...')
                # duplicate default as dstName
                print(f'\t\tduplicating default as {dstFileName}...')
                dstPath = os.path.join(self.sourcesFolder, dstFileName)
                if os.path.exists(dstPath):
                    shutil.rmtree(dstPath)
                shutil.copytree(self.defaultSourcePath, dstPath)
                dstFont = OpenFont(dstPath, showInterface=False)
                # copy glyphNames from srcName to dstName
                print('\t\tcopying source glyphs to new font...')
                for glyphName in glyphNames:
                    if glyphName not in srcFont:
                        continue
                    srcGlyph = srcFont[glyphName]
                    # print(f'\t\t\tcopying {glyphName} from {srcFileName} to {dstFileName}...')
                    dstFont.insertGlyph(srcGlyph, name=glyphName)
                # copy glyphNames from default to srcName
                print('\t\tcopying default glyphs to source font...')
                for glyphName in glyphNames:
                    if glyphName not in self.defaultFont:
                        continue
                    defaultGlyph = self.defaultFont[glyphName]
                    # print(f'\t\t\tcopying {glyphName} from default to {srcFileName}...')
                    srcFont.insertGlyph(defaultGlyph, name=glyphName)
                # save fonts
                if not preflight:
                    print(f'\t\tsaving fonts...')
                    srcFont.close(save=True)
                    dstFont.close(save=True)

                print()

        print('...done!\n')

    def sparsifySources(self, parametric=True, tuning=True, reference=True):
        pass

    def collectSources(self, parametric=True, tuning=True, reference=True):
        ufoPaths = []
        if parametric:
            ufoPaths += self.sourcesPaths
        if tuning:
            ufoPaths += self.tuningSourcesPaths
        if reference:
            ufoPaths += self.referenceSourcesPaths.values()
        return ufoPaths

    # creating files

    def createParametricSources(self, parameters, minSource=True, maxSource=True):
        '''Create fresh min/max sources for parametric axes from default.'''
        if self.verbose:
            print(f'creating parametric sources...')

        for parameter in parameters:
            if minSource:
                minSourcePath = self.defaultSourcePath.replace(self.defaultName, f'{parameter}min')
                if self.verbose:
                    print(f'\tcreating {os.path.split(minSourcePath)[-1]}...')
                if os.path.exists(minSourcePath):
                    if self.verbose:
                        print(f'\t{os.path.split(minSourcePath)[-1]} already exists, skipping...')
                else:
                    shutil.copytree(self.defaultSourcePath, minSourcePath)
            if maxSource:
                maxSourcePath = self.defaultSourcePath.replace(self.defaultName, f'{parameter}max')
                if self.verbose:
                    print(f'\tcreating {os.path.split(maxSourcePath)[-1]}...')
                if os.path.exists(maxSourcePath):
                    if self.verbose:
                        print(f'\t{os.path.split(minSourcePath)[-1]} already exists, skipping...')
                else:
                    shutil.copytree(self.defaultSourcePath, maxSourcePath)

        if self.verbose:
            print(f'...done.\n')

    def createMeasurementsFile(self):
        '''Create a fresh measurements file.'''
        if self.verbose:
            print('creating measurements file...')
        measurements = {
            'font'   : {},
            'glyphs' : {},
        }
        if os.path.exists(self.measurementsPath):
            print(f'{self.measurementsPath} already exists.\n')
            return
        with open(self.measurementsPath, 'w', encoding='utf-8') as f:
            json.dump(measurements, f, indent=2)

    def createSmartSetsFile(self):
        '''Create a fresh smart sets file.'''
        if self.verbose:
            print('creating smart sets file...')
        if os.path.exists(self.smartSetsPath):
            print(f'{self.smartSetsPath} already exists.\n')
            return
        with open(self.smartSetsPath, 'w') as f:
            # add boilerplate smart sets
            pass

    def createGlyphConstructionFile(self):
        '''Create a fresh glyph construction file.'''
        if self.verbose:
            print('creating glyph construction file...')
        if os.path.exists(self.glyphConstructionsPath):
            print(f'{self.glyphConstructionsPath} already exists.\n')
            return
        with open(self.glyphConstructionsPath, 'w') as f:
            pass

    # copy from default

    def copyGlyphsFromDefault(self, glyphNames, parametric=True, tuning=False, reference=False):
        '''Copy default glyphs to all sources.'''
        ufoPaths = self.collectSources(parametric=parametric, tuning=tuning, reference=reference)

        print(f'copying glyphs from the default to all other sources...')

        for dstPath in ufoPaths:
            if dstPath == self.defaultSourcePath:
                continue

            print(f'\tcopying glyphs to {os.path.split(dstPath)[-1]}...')
            dstFont = OpenFont(dstPath, showInterface=False)
            for glyphName in glyphNames:
                if glyphName not in self.defaultFont:
                    continue
                print(f'\t\tcopying /{glyphName}...')
                dstFont[glyphName] = self.defaultFont[glyphName]
            dstFont.save()

        print('...done!\n')

    def copyGroupsFromDefault(self, parametric=True, tuning=True, reference=True):
        '''Copy groups from the default source to other sources.'''

        ufoPaths = self.collectSources(parametric=parametric, tuning=tuning, reference=reference)

        print(f'copying groups from the default to all other sources...')

        for dstPath in ufoPaths:
            if dstPath == self.defaultSourcePath:
                continue

            print(f'\tcopying groups to {os.path.split(dstPath)[-1]}...')
            dstFont = OpenFont(dstPath, showInterface=False)
            dstFont.groups.clear()
            dstFont.groups.update(self.defaultFont.groups)
            dstFont.save()

        print('...done!\n')

    def copyKerningFromDefault(self, parametric=True, tuning=True, reference=True):
        '''Copy glyphs from the default source to other sources.'''

        print(f'copying kerning from the default to all other sources...')

        ufoPaths = self.collectSources(parametric=parametric, tuning=tuning, reference=reference)

        for dstPath in ufoPaths:
            if dstPath == self.defaultSourcePath:
                continue

            print(f'\tcopying kerning to {os.path.split(dstPath)[-1]}...')
            dstFont = OpenFont(dstPath, showInterface=False)
            dstFont.kerning.clear()
            dstFont.kerning.update(self.defaultFont.kerning)
            dstFont.save()

        print('...done!\n')

    def copyUnicodesFromDefault(self, parametric=True, tuning=True, reference=True, preflight=False):
        '''Copy unicodes from the default source to all other sources.'''

        ufoPaths = self.collectSources(parametric=parametric, tuning=tuning, reference=reference)

        print(f'copying all unicodes from the default to all other sources...')
        for dstPath in ufoPaths:
            if dstPath == self.defaultSourcePath:
                continue

            dstFont = OpenFont(dstPath, showInterface=False)

            print(f'\tcopying unicodes to {os.path.split(dstPath)[-1]}...')
            for glyphName in self.defaultFont.glyphOrder:
                if glyphName not in self.defaultFont or glyphName not in dstFont:
                    continue
                if dstFont[glyphName].unicodes != self.defaultFont[glyphName].unicodes:
                    print(f'\t\tcopying unicodes in {glyphName}...')
                    if not preflight:
                        dstFont[glyphName].unicodes = self.defaultFont[glyphName].unicodes

            if not preflight:
                print(f'\tsaving font...')
                dstFont.save()

        print('...done!\n')

    def copyGlyphOrderFromDefault(self, parametric=True, tuning=True, reference=True, preflight=False, trim=False):
        '''Copy glyph order from the default source to all other sources.'''

        ufoPaths = self.collectSources(parametric=parametric, tuning=tuning, reference=reference)

        print(f'copying glyph order from the default to all other sources...')
        for dstPath in ufoPaths:
            if dstPath == self.defaultSourcePath:
                continue
            dstFont = OpenFont(dstPath, showInterface=False)
            print(f'\tcopying default glyph order to {os.path.split(dstPath)[-1]}...')
            dstFont.templateGlyphOrder = self.defaultFont.templateGlyphOrder

            if trim:
                for g in dstFont:
                    if g.name not in srcFont:
                        print(f'\t\tdeleting glyph /{g.name}...')
                        del dstFont[g.name]

            if not preflight:
                # print('\tsaving...')
                dstFont.save()
            dstFont.close()

        print('...done!\n')

    # tuning

    def createTuningSources(self, sparse=False):
        '''Initialize tuning sources for all blended locations.'''
        if self.verbose:
            print('creating tuning sources...')

        for styleName in self.blendedSources.keys():

            if 'opsz' not in styleName and 'wght' not in styleName and 'wght' not in styleName:
                continue

            ufoPath = os.path.join(self.tuningSourcesFolder, f'{styleName}.ufo')
            if os.path.exists(ufoPath):
                continue

            if self.verbose:
                print(f'\tcreating {styleName}...')

            # duplicate default
            shutil.copytree(self.defaultSourcePath, ufoPath)

            f = OpenFont(ufoPath, showInterface=False)

            if sparse:
                for glyphName in f.glyphOrder:
                    f.removeGlyph(glyphName)

            f.info.styleName = styleName
            f.kerning.clear()
            f.features.text = ''

            f.close(save=True)

        if self.verbose:
            print('...done!\n')

    def calculateTuningSources(self, glyphNames, levels=[1, 2, 3], tuneBaseGlyphs=True, locations=[]):
        '''Calculate tuning sources for glyphs based on reference default source.'''

        if not locations:
            locations = self.tuningSources.keys()

        operator = UFOOperator()
        operator.read(self.designspacePath)
        operator.loadFonts()

        referenceSources = { '_'.join(k.split('_')[1:]): OpenFont(v, showInterface=False) for k, v in self.referenceSourcesPaths.items() }

        if tuneBaseGlyphs:
            baseGlyphs = []
            for glyphName in glyphNames:
                if glyphName not in self.defaultFont:
                    continue
                g = self.defaultFont[glyphName]
                for c in g.components:
                    baseGlyphs.append(c.baseGlyph)
            baseGlyphs = set(baseGlyphs)
            glyphNames = list(baseGlyphs) + glyphNames

        # TO-DO: reverse loop order? iterate through tuning sources 1st, then glyph names 2nd (faster?)

        for glyphName in glyphNames:
            if glyphName not in self.defaultFont:
                print(f'glyph /{glyphName} not in default font, skipping...\n')
                continue
            glyphDefault = self.defaultFont[glyphName]

            totalDelta = 0

            if self.verbose:
                print(f'calculating tuning sources for /{glyphName}...\n')

            for styleName, ufoPath in self.tuningSources.items():
                if styleName not in locations:
                    continue

                styleNameParts = styleName.split('_')
                if len(styleNameParts) not in levels:
                    continue

                if self.verbose:
                    print(f'\ttuning {styleName}... ', end='')

                # get blended glyph (parametric)
                blendedLocation = { part[:4]: int(part[4:]) for part in styleNameParts }
                parametricLocation = getEffectiveLocation(self.designspacePath, blendedLocation)
                blendedGlyph = RGlyph(instantiateGlyph(operator, glyphName, parametricLocation))

                # get reference glyph
                blendedReference = referenceSources[styleName][glyphName]

                # make tuning glyph
                tuningGlyph = makeTuningGlyph(blendedGlyph, blendedReference, glyphDefault) # matchingPoints

                deltaValues = calculateDeltaValues(glyphDefault, tuningGlyph)
                if self.verbose:
                    print(f"Σ {deltaValues['total']:.2f}")

                totalDelta += deltaValues['total']

                # save glyph to tuning source
                tuningSource = OpenFont(ufoPath, showInterface=False)
                tuningSource.insertGlyph(tuningGlyph, name=glyphName)
                tuningSource.save()

            if self.verbose:
                print(f'\n\taverage delta: Σ {totalDelta / len(self.tuningSources):.2f}\n')

        if self.verbose:
            print('...done!\n')

    def resetTuningSources(self):
        '''Clear all glyphs from all tuning sources.'''

        if self.verbose:
            print('resetting tuning sources...\n')

        for styleName, ufoPath in self.tuningSources.items():
            f = OpenFont(ufoPath, showInterface=False)
            if self.verbose:
                print(f'\tresetting all glyphs from {styleName}...')
            for glyphName in self.defaultFont.glyphOrder:
                f.insertGlyph(self.defaultFont[glyphName], name=glyphName)
            f.glyphOrder = self.defaultFont.glyphOrder
            f.close(save=True)

        if self.verbose:
            print('\n...done!\n')

    # tweaking

    def tweakReferenceSource(self, styleName, parameters, glyphNames=None):
        pass

    def tweakReferenceSources(self, tweaks, glyphNames=None, preflight=True):

        # convert blended locations to parametric
        tweakParameters = {}
        for styleName, blendedLocation in tweaks.items():
            for part in styleName.split('_'):
                name, value = part[:4], part[4:]
                blendedLocation[name] = int(value)
            # get parametric location
            parametersAll = getEffectiveLocation(self.designspacePath, blendedLocation)
            # filter out child parameters
            parametersChildren = {}
            for parentParameter, parentValue in blendedLocation.items():
                for param in self.measurements['font'].keys():
                    if self.measurements['font'][param]['parent'] == parentParameter:
                        if param in parametersAll:
                            parametersChildren[param] = int(parametersAll[param])
            tweakParameters[styleName] = parametersChildren

        # tweak reference sources
        operator = UFOOperator()
        operator.read(self.designspacePath)
        operator.loadFonts()

        print(f'parametrically tweaking reference sources...')

        for styleName in tweakParameters.keys():
            print(f'\ttweaking {styleName}...')
            # open reference source
            referenceSourceName = f'Amstelvar-{self.subFamily}_{styleName}'
            referenceSourcePath = self.referenceSourcesPaths.get(referenceSourceName)
            referenceSource = OpenFont(referenceSourcePath, showInterface=False)
            # get current blend parameters for this style
            parameters = self.blendedSources[styleName]
            # apply tweaks to blend parameters
            for k, v in tweakParameters[styleName].items():
                print(f'\t\t{k}: {parameters[k]} -> {v}')
                parameters[k] = v
            # instantiate glyphs from parameters
            for glyphName in glyphNames:
                print(f'\t\tinstantiating {glyphName}...')
                g = instantiateGlyph(operator, glyphName, parameters)
                referenceSource[glyphName] = RGlyph(g)
            # close and save reference source
            if not preflight:
                print(f'\t\tsaving...')
                referenceSource.close(save=True)
            else:
                referenceSource.openInterface()

        print('...done!\n')

    # designspace

    def getAxisName(self, tag):
        name = tag
        if self.useLongAxisNames:
            if tag in self.measurements['font']:
                name = self.measurements['font'][tag]['description']
            elif tag in self.parametricAxesNames:
                name = self.parametricAxesNames[tag]
            elif tag in self.blendedAxes.keys():
                name = self.blendedAxes[tag]['name']
        return name

    def getAxisTag(self, name):
        for tag in self.measurements['font']:
            if name == self.measurements['font'][tag].get('description'):
                return tag

    def getParametricAxesFromSourceNames(self, customAxes={}):

        parametricAxesAsDict = {}
        for tag in self.parametricAxes:
            # get default value
            if tag in self.measurementsDefault.values:
                defaultValue = permille(self.measurementsDefault.values[tag], self.defaultFont.info.unitsPerEm)
            elif tag in customAxes:
                defaultValue = customAxes[tag]

            # get min/max values from file names
            values = []
            for ufo in self.sourcesPaths:
                if tag in ufo:
                    fileName = os.path.splitext(os.path.split(ufo)[-1])[0]
                    if not self.shortSourceNames:
                        fileName = fileName.split('_')[-1]
                    value = int(fileName[4:])
                    values.append(value)
            if len(values) == 2:
                values.sort()
                minValue, maxValue = values
            elif len(values) == 1:
                values.append(defaultValue)
                values.sort()
                minValue, maxValue = values
            else:
                print(f'ERROR: {tag}: {values}')
                continue

            # optinal: get long axis name from measurements file
            axisName = self.getAxisName(tag)

            parametricAxesAsDict[tag] = {
                'name'    : axisName,
                'minimum' : minValue,
                'maximum' : maxValue,
                'default' : defaultValue,
                'hidden'  : self.parametricAxesHidden,
            }

        return parametricAxesAsDict

    def makeParentParametricAxis(self, parentAxisTag, parametricAxes, parentDefaultTag):

        parentAxisName = self.getAxisName(parentAxisTag)
        parentDefaultName = self.getAxisName(parentDefaultTag)

        defaultValue = parametricAxes[parentDefaultName]['default']
        minValues = []
        maxValues = []
        for axisTag, axis in parametricAxes.items():
            axisShift = defaultValue - axis['default']
            minValue  = axis['minimum'] + axisShift
            maxValue  = axis['maximum'] + axisShift
            minValues.append(minValue)
            maxValues.append(maxValue)

        parentAxis = {
            'name'    : parentAxisName,
            'default' : defaultValue,
            'minimum' : min(minValues),
            'maximum' : max(maxValues),
        }

        mappingValues = set(minValues + maxValues)
        mappings = {}
        for mappingValue in sorted(mappingValues):
            mappings[mappingValue] = {}
            for axisTag, axis in parametricAxes.items():
                axisName = self.getAxisName(axisTag)
                axisShift = defaultValue - axis['default']
                value = mappingValue - axisShift
                mappings[mappingValue][axisName] = value

        return parentAxis, mappings

    def addParametricAxes(self, customAxes={}):
        '''Add parametric axes to the designspace.'''

        if self.verbose:
            print('\tadding parametric axes...')

        parametricAxes = self.getParametricAxesFromSourceNames(customAxes=customAxes)

        for tag, attrs in parametricAxes.items():
            axis = AxisDescriptor()
            axis.tag  = tag
            for attr, value in attrs.items():
                setattr(axis, attr, value)
            self.designspace.addAxis(axis)

    def addParametricSources(self, familyName=None):
        '''Add parametric sources to the designspace.'''
        if self.verbose:
            print('\tadding parametric sources...')

        for tag in self.parametricAxes:
            for ufoPath in self.sourcesPaths:
                if tag in ufoPath:
                    axisName = self.getAxisName(tag)
                    src = SourceDescriptor()
                    src.path = ufoPath
                    src.familyName = self.familyName if not familyName else familyName
                    L = self.defaultLocation.copy()

                    fileName = os.path.splitext(os.path.split(ufoPath)[-1])[0]
                    if self.shortSourceNames:
                        fileName = fileName.split('_')[-1]

                    value = int(fileName[4:])
                    src.styleName = src.name = f'{tag}{value}'
                    L[axisName] = value
                    src.location = L
                    self.designspace.addSource(src)

    def addDefaultSource(self, familyName=None):
        '''Add the default source to the designspace.'''

        if not self.designspace:
            return

        src = SourceDescriptor()
        src.path       = self.defaultSourcePath
        src.familyName = self.familyName if not familyName else familyName
        src.styleName  = src.name = self.defaultName
        src.location   = self.defaultLocation

        self.designspace.addSource(src)

    def addTuningAxes(self):
        '''Add tuning axes to the designspace.'''

        if self.verbose:
            print('\tadding tuning axes...')

        for styleName, axis in self.tuningAxes.items():
            # print(f'\t\tadding tuning axis: {styleName} {axis.tag}...')
            self.designspace.addAxis(axis)

    def addTuningSources(self, familyName=None):
        '''Add tuning sources to the designspace.'''

        if self.verbose:
            print('\tadding tuning sources...')

        for styleName, axis in self.tuningAxes.items():
            tuningSourcePath = self.tuningSources[styleName]
            axisName = axis.tag if not self.useLongAxisNames else styleName
            # print(f'\t\tadding tuning source: {styleName} {axis.tag}...')
            src = SourceDescriptor()
            src.path = tuningSourcePath
            src.familyName = self.familyName if not familyName else familyName
            src.styleName = src.name = styleName
            L = self.defaultLocation.copy()
            L[axisName] = axis.maximum
            src.location = L
            self.designspace.addSource(src)

    def addBlendedAxes(self):
        '''Add blended axes to the designspace.'''
        if self.verbose:
            print('\tadding blended axes...')

        for tag in self.blendedAxes.keys():
            a = AxisDescriptor()
            a.name    = self.blendedAxes[tag]['name'] if self.useLongAxisNames else tag
            a.tag     = tag
            a.minimum = self.blendedAxes[tag]['minimum']
            a.maximum = self.blendedAxes[tag]['maximum']
            a.default = self.blendedAxes[tag]['default']
            self.designspace.addAxis(a)

    def addBlendedSources(self):
        '''Add blended sources (mappings) to the designspace.'''

        blendedAxes    = self.blendedAxes
        blendedSources = self.blendedSources

        if self.verbose:
            print('\tadding blend mappings...')

        for styleName in blendedSources.keys():
            m = AxisMappingDescriptor()

            # get input value from style name
            inputLocation = {}
            for param in styleName.split('_'):
                tag = param[:4]
                value = int(param[4:])
                # get axis name
                axisName  = blendedAxes[tag]['name'] if self.useLongAxisNames else tag
                inputLocation[axisName] = value

            # get output value from blends.json file
            outputLocation = {}
            for tag, axisValue in blendedSources[styleName].items():
                axisName = self.getAxisName(tag)
                outputLocation[axisName] = int(axisValue)

            # set value for corner tuning axes
            if self.tuning:
                for tuningStyleName, tuningAxis in self.tuningAxes.items():
                    if styleName == tuningStyleName:
                        outputLocation[tuningAxis.name] = tuningAxis.maximum
                    else:
                        outputLocation[tuningAxis.name] = tuningAxis.default

            m.inputLocation  = inputLocation
            m.outputLocation = outputLocation

            self.designspace.addAxisMapping(m)

    def addInstances(self, familyName=None):
        '''Add instances to the designspace.'''

        familyName_ = self.familyName if not familyName else familyName

        if self.verbose:
            print('\tadding instances...')

        # add the default source as an instance
        I = InstanceDescriptor()
        I.familyName = familyName_
        I.styleName = I.name = self.defaultName
        I.designLocation = self.defaultLocation
        I.filename = os.path.join('instances', f"{familyName_.replace(' ', '-')}_{self.defaultName}.ufo")
        # if self.verbose:
        #     print(f'\t\tadding {I.styleName}...')
        self.designspace.addInstance(I)

        for styleName in self.blendedSources.keys():
            # add only opsz/wght/wdth as instances
            if not ('opsz' in styleName or 'wght' in styleName or 'wdth' in styleName):
                continue

            L = self.defaultLocation.copy()
            for axisTag, value in self.blendedSources[styleName].items():
                axisName = self.getAxisName(axisTag)
                L[axisName] = value

            I = InstanceDescriptor()
            I.familyName = familyName_
            I.styleName = I.name = styleName.replace('_', ' ')
            I.designLocation = L
            I.filename = os.path.join('instances', f"{familyName_.replace(' ', '-')}_{styleName}.ufo")
            # if self.verbose:
            #     print(f'\t\tadding {I.styleName}...')
            self.designspace.addInstance(I)

    # building

    def buildDesignspace(self, instances=False):
        '''Build designspace file from source data.'''

        if self.verbose:
            print(f'building {os.path.split(self.designspacePath)[-1]}...')

        self.designspace = DesignSpaceDocument()

        self.addBlendedAxes()
        self.addParametricAxes()

        if self.tuning:
            self.addTuningAxes()

        self.addBlendedSources()
        self.addDefaultSource()
        self.addParametricSources()

        if self.tuning:
            self.addTuningSources()

        if instances:
            self.addInstances()

        self.addCustomKeysToLib()

        self.save()

    def buildInstances(self, clear=True):
        '''Build UFO instances for blended sources.'''
        pass

    def buildVariableFont(self, debug=False, featureWriter=True, noGDEF=False, subset=None):
        '''Build avar2 variable font from designspace.'''

        print(f'generating variable font for {self.designspaceFile}...')

        D = DesignSpaceDocument()
        D.read(self.designspacePath)
        print(f'\tloading sources...')
        for src in D.sources:
            if debug:
                print(f'\t\tloading {src.familyName} {src.styleName}...')
            src.font = Font(src.path)

        # generate variable font with fontmake

        if not self.tuning:
            varFontPath = self.varFontPath.replace('.ttf', '_no-tuning.ttf')
        else:
            varFontPath = self.varFontPath

        if 'PYTHONHOME' in os.environ:
           del os.environ['PYTHONHOME']

        print(f"\tbuilding avar2 font...", end=' ')

        cmd  = ['/Library/Frameworks/Python.framework/Versions/3.11/bin/fontmake']
        cmd += ['-m', self.designspacePath]
        cmd += ['-o', 'variable']
        cmd += ['--output-path', varFontPath]
        if not featureWriter:
            cmd += ['--feature-writer', 'None']
        if noGDEF:
            cmd += ['--no-generate-GDEF']
        cmd += ['--keep-direction']
        cmd += ['--verbose WARNING']
        cmd  = ' '.join(cmd)

        with subprocess.Popen(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as p:
            for line in p.stdout.readlines():
                print(line,)
            retval = p.wait()

        print(f'({os.path.exists(varFontPath)})')

        # subset variable font with pyftsubset
        if subset:
            # subsets must exist in the project’s SmartSets file
            glyphNames = self.smartSets.get(subset)
            if glyphNames:
                print(f'\tsubsetting font ({subset})...')
                font = TTFont(varFontPath)
                subsetter = Subsetter()
                subsetter.populate(glyphs=glyphNames)
                subsetter.subset(font)
                font.save(varFontPath)
            else:
                print(f'\tsubsetting aborted: no subset glyphs available.')

        print('...done.\n')

    # saving

    def cleanupSources(self, parametric=True, tuning=True, reference=True, clearFontLibs=True, clearGlyphLibs=True, clearFontGuides=True, clearGlyphGuides=True, clearMarks=True, clearLayers=True, preflight=False, ignoreLayers=[]):
        '''Remove unnecessary data from UFO sources.'''

        # delete all font libs except these:
        ignoreFontLibs = [
            'com.typemytype.robofont.italicSlantOffset',
            'com.typemytype.robofont.segmentType',
        ]

        # delete all layers except these:
        ignoreLayers += ['foreground']

        if parametric:
            cleanupSources(self.sourcesFolder,
                    clearFontLibs=clearFontLibs,
                    clearGlyphLibs=clearGlyphLibs,
                    clearFontGuides=clearFontGuides,
                    clearGlyphGuides=clearGlyphGuides,
                    clearMarks=clearMarks,
                    clearLayers=clearLayers,
                    preflight=preflight,
                    ignoreFontLibs=ignoreFontLibs,
                    ignoreLayers=ignoreLayers,
                    # verbose=self.verbose
                )

        if tuning:
            cleanupSources(self.tuningSourcesFolder,
                    clearFontLibs=clearFontLibs,
                    clearGlyphLibs=clearGlyphLibs,
                    clearFontGuides=clearFontGuides,
                    clearGlyphGuides=clearGlyphGuides,
                    clearMarks=clearMarks,
                    clearLayers=clearLayers,
                    preflight=preflight,
                    ignoreFontLibs=ignoreFontLibs,
                    ignoreLayers=ignoreLayers,
                    # verbose=self.verbose
                )

        if reference:
            cleanupSources(self.referenceSourcesFolder,
                    clearFontLibs=clearFontLibs,
                    clearGlyphLibs=clearGlyphLibs,
                    clearFontGuides=clearFontGuides,
                    clearGlyphGuides=clearGlyphGuides,
                    clearMarks=clearMarks,
                    clearLayers=clearLayers,
                    preflight=preflight,
                    ignoreFontLibs=ignoreFontLibs,
                    ignoreLayers=ignoreLayers,
                    # verbose=self.verbose
                )

    def normalizeSources(self, parametric=True, tuning=True, reference=True):
        '''Normalize UFO sources.'''

        if parametric:
            normalizeSources(self.sourcesFolder, onlyModified=False, writeModTimes=False, verbose=self.verbose)

        if tuning:
            normalizeSources(self.tuningSourcesFolder, onlyModified=False, writeModTimes=False, verbose=self.verbose)

        if reference:
            normalizeSources(self.referenceSourcesFolder, onlyModified=False, writeModTimes=False, verbose=self.verbose)

    def addCustomKeysToLib(self):
        '''Save paths to data files in the designspace lib.'''

        if self.verbose:
            print('\tadding custom keys to lib...')

        if os.path.exists(self.smartSetsPath):
            self.designspace.lib[smartSetsPathKey] = os.path.relpath(self.smartSetsPath, self.sourcesFolder)

        if os.path.exists(self.measurementsPath):
            self.designspace.lib[measurementsPathKey] = os.path.relpath(self.measurementsPath, self.sourcesFolder)

        if os.path.exists(self.glyphConstructionsPath):
            self.designspace.lib[glyphConstructionsPathKey] = os.path.relpath(self.glyphConstructionsPath, self.sourcesFolder)

        if os.path.exists(self.referenceFontPath):
            self.designspace.lib[referenceFontPathKey] = os.path.relpath(self.referenceFontPath, self.sourcesFolder)

    def save(self):
        '''Save current designspace to file.'''

        if not self.designspace:
            return

        if self.verbose:
            print(f'\tsaving designspace...', end=' ')

        self.designspace.write(self.designspacePath)
        if self.verbose:
            print(os.path.exists(self.designspacePath))
            print()

    # project info

    def printAxes(self):
        '''Print a list of all variation axes in this project.'''

        measurements = {}
        for d in self.measurementsDefault.definitions:
            name, description = d[0], d[7]
            measurements[name] = description

        print('\n### Parametric axes\n')
        for n, axis in enumerate(self.parametricAxes):
            print(f'{n+1}. `{axis}` {measurements.get(axis)}')

        print('\n### Tuning axes\n')
        for n, styleName in enumerate(self.tuningAxes.keys()):
            tuningAxis = self.tuningAxes[styleName]
            print(f"{n+1}. `{tuningAxis.tag}` {styleName.replace('_', ' ')}")

        print()

    def printSettings(self):
        '''Print an overview of this project’s settings.'''

        txt  = f'base folder: {self.baseFolder}\n'
        txt += f'family name: {self.familyName}\n\n'
        # txt += f'settings file: {self.settingsFile}\n'
        # txt += f'settings path: {self.settingsPath} ({os.path.exists(self.settingsPath)})\n\n'

        txt += f'designspace file: {self.designspaceFile}\n'
        txt += f'designspace path: {self.designspacePath} ({os.path.exists(self.designspacePath)})\n\n'

        txt += f'sources folder name: {self.sourcesFolderName}\n'
        txt += f'sources folder path: {self.sourcesFolder} ({os.path.exists(self.sourcesFolder)})\n'
        txt += f'sources paths: {self.sourcesPaths}\n\n'

        txt += f'default name: {self.defaultName}\n'
        txt += f'default path: {self.defaultSourcePath} ({os.path.exists(self.defaultSourcePath)})\n'
        txt += f'default location: {self.defaultLocation}\n\n'

        txt += f'measurements file: {self.measurementsFile}\n'
        txt += f'measurements path: {self.measurementsPath} ({os.path.exists(self.measurementsPath)})\n\n'
        # txt += f'measurements data: {self.measurements}\n\n'

        txt += f'smart sets file: {self.smartSetsFile}\n'
        txt += f'smart sets path: {self.smartSetsPath} ({os.path.exists(self.smartSetsPath)})\n\n'
        # txt += f'smart sets data: {self.smartSets}\n\n'

        txt += f'blends file: {self.blendsFile}\n'
        txt += f'blends path: {self.blendsPath} ({os.path.exists(self.blendsPath)})\n'
        txt += f'blended axes: {list(self.blendedAxes.keys())}\n'
        txt += f'blended sources: {list(self.blendedSources.keys())}\n\n'

        txt += f'tuning folder name: {self.tuningSourcesFolderName}\n'
        txt += f'tuning folder path: {self.tuningSourcesFolder} ({os.path.exists(self.tuningSourcesFolder)})\n'
        txt += f'tuning sources paths: {self.tuningSourcesPaths}\n\n'

        txt += f'reference folder name: {self.referenceSourcesFolderName}\n'
        txt += f'reference folder path: {self.referenceSourcesFolder} ({os.path.exists(self.referenceSourcesFolder)})\n'
        txt += f'reference sources paths: {self.referenceSourcesPaths.values()}\n'
        txt += f'reference blends path: {self.referenceBlendsPath} ({os.path.exists(self.referenceBlendsPath)})\n'
        txt += f'reference font path: {self.referenceFontPath} ({os.path.exists(self.referenceFontPath)})\n\n'

        txt += f'instances folder name: {self.instancesFolderName}\n'
        txt += f'instances folder path: {self.instancesFolder} ({os.path.exists(self.instancesFolder)})\n\n'

        txt += f'fonts folder name: {self.fontsFolderName}\n'
        txt += f'fonts folder: {self.fontsFolder} ({os.path.exists(self.fontsFolder)})\n\n'
        txt += f'variable font file: {self.varFontFile}\n'
        txt += f'variable font path: {self.varFontPath} ({os.path.exists(self.varFontPath)})\n\n'

        print(txt)

    # validation

    def validateDesignspace(self, locations=True, mappings=True, instances=True):
        '''Validate range of designspace locations.'''
        validateDesignspace(self.designspacePath, locations=locations, mappings=mappings, instances=instances)

    def validateSources(self, width=False, left=False, right=False, points=True, components=True, anchors=True, unicodes=True, parametric=True, tuning=True, reference=True):
        '''Validate glyph attributes in all sources against the default.'''

        options = {
            'width'      : width,
            'left'       : left,
            'right'      : right,
            'points'     : points,
            'components' : components,
            'anchors'    : anchors,
            'unicodes'   : unicodes,
        }

        txt = 'validating sources...\n\n'
        for check in options:
            if options[check]:
                txt += f'\t- {check}\n'
        txt += '\n'

        # get default font
        txt += f'\tdefault font: {self.defaultFont.info.familyName} {self.defaultFont.info.styleName}\n\n'

        # get target sources
        targetPaths = []
        if parametric:
            targetPaths += self.sourcesPaths
        if tuning:
            targetPaths += self.tuningSourcesPaths
        if reference:
            targetPaths += self.referenceSourcesPaths.values()

        if self.defaultSourcePath in targetPaths:
            targetPaths.remove(self.defaultSourcePath)
        targetFonts = [OpenFont(f, showInterface=False) for f in targetPaths]

        txt += validateFonts(targetFonts, self.defaultFont, options)
        txt += '...done!\n\n'

        print(txt)

    # proofing

    def proofGlyphMemes(self, glyphNames, anchors=True, proofsFolder=None):
        '''Build glyph meme PDF proofs.'''

        if proofsFolder:
            glyphMemesFolder = proofsFolder
        else:
            glyphMemesFolder = os.path.join(self.proofsFolder, 'PDF', 'glyph-memes')

        for glyphName in glyphNames:
            P = GlyphMemeProofer(glyphName, self.designspacePath)
            P.anchorsDraw = anchors
            P.draw()

            pdfFileName = os.path.splitext(os.path.split(self.designspacePath)[-1])[0]

            P.save(glyphMemesFolder, pdfFileName)

    def proofSourcesGlyphSet(self, familyName=None, showCompatible=False, validateComposites=True, proofsFolder=None):
        '''Build glyph set PDF proofs.'''
        if not familyName:
            familyName = self.familyName

        sourcePaths = sorted(glob.glob(f'{self.sourcesFolder}/*.ufo'))

        if proofsFolder:
            glyphsetProofsFolder = proofsFolder
        else:
            glyphsetProofsFolder = os.path.join(self.proofsFolder, 'PDF', 'glyphset')

        P = GlyphSetProofer(f'{familyName}', self.defaultSourcePath, sourcePaths, self.glyphConstructionsPath)
        P.checksShowCompatible = showCompatible
        P.validateComposites = validateComposites
        P.build(savePDF=True, folder=glyphsetProofsFolder, splitSave=True)

    def proofBlends(self, glyphNames, margins=True, labels=True, levels=False, levelsShow=[1, 2, 3, 4], header=True, footer=True, points=False, proofsFolder=None): # familyName=None
        '''Build PDF proof of blends.'''

        B = BlendsPreview(self.designspacePath)

        if self.referenceFontPath:
            B.compareFontPath = self.referenceFontPath
            B.compare = True
        else:
            B.compare = False

        designspace = DesignSpaceDocument()
        designspace.read(self.designspacePath)

        blendedAxes = ['opsz', 'wght', 'wdth']

        axesList = []
        for axis in designspace.axes:
            if axis.tag in blendedAxes:
                axesList.append((axis.tag, [int(axis.minimum), int(axis.default), int(axis.maximum)]))

        B.axesList   = axesList
        B.margins    = margins
        B.labels     = labels
        B.levels     = levels
        B.levelsShow = levelsShow
        B.header     = header
        B.footer     = footer
        B.points     = points

        if proofsFolder:
            blendsFolder = proofsFolder
        else:
            blendsFolder = os.path.join(self.proofsFolder, 'PDF', 'blending')

        for glyphName in glyphNames:
            if not glyphName:
                continue
            B.draw(glyphName)

            pdfFileName = os.path.splitext(os.path.split(self.designspacePath)[-1])[0]

            B.save(blendsFolder, pdfFileName)

    def proofTuning(self, glyphNames, referenceSource, levels=[1], proofsFolder=None):
        '''Build PDF proofs of tuning sources.'''

        if proofsFolder:
            tuningProofsFolder = proofsFolder
        else:
            tuningProofsFolder = os.path.join(self.proofsFolder, 'PDF', 'tuning')

        T = TuningPreview(self, referenceSource)

        for glyphName in glyphNames:
            # skip composite glyphs
            defaultGlyph = self.defaultFont[glyphName]
            if defaultGlyph.components:
                continue

            T.draw(glyphName, levels=levels, calibration=False)

            pdfFileName = os.path.splitext(os.path.split(self.designspacePath)[-1])[0]
            T.save(tuningProofsFolder, pdfFileName)








