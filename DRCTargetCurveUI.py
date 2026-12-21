# DRCTargetCurveUI.py
# Copyright (C) 2013 - Tobias Wenig
#            tobiaswenig@yahoo.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>

import inspect
import math
import re

import gi
from gi.repository import RB
from gi.repository import Gtk

from DependsWrapper import DependsWrapperImpl
import DRCFileTool


def calculateFrequencyResponse(impulse, sampleRate):
    if len(impulse) == 0 or sampleRate <= 0:
        return []

    fftSize = 1 << (len(impulse) - 1).bit_length()
    fftData = [complex(sample, 0.0) for sample in impulse]
    fftData.extend([0j] * (fftSize - len(fftData)))

    j = 0
    for i in range(1, fftSize):
        bit = fftSize >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j ^= bit
        if i < j:
            fftData[i], fftData[j] = fftData[j], fftData[i]

    length = 2
    while length <= fftSize:
        angle = -2.0 * math.pi / length
        wLength = complex(math.cos(angle), math.sin(angle))
        for offset in range(0, fftSize, length):
            w = 1.0 + 0.0j
            halfLength = length // 2
            for i in range(halfLength):
                even = fftData[offset + i]
                odd = fftData[offset + i + halfLength] * w
                fftData[offset + i] = even + odd
                fftData[offset + i + halfLength] = even - odd
                w *= wLength
        length *= 2

    response = []
    for binIndex in range(fftSize // 2 + 1):
        frequency = binIndex * sampleRate / fftSize
        magnitude = abs(fftData[binIndex])
        if magnitude > 0:
            response.append((frequency, 20.0 * math.log10(magnitude)))
        else:
            response.append((frequency, -200.0))

    audibleResponse = [
        value for value in response if 20.0 <= value[0] <= sampleRate / 2.0
    ]
    if not audibleResponse:
        return response
    referenceLevel = max(value[1] for value in audibleResponse)
    return [(frequency, db - referenceLevel)
            for frequency, db in response]


class FrequencyResponsePlot(Gtk.DrawingArea):
    def __init__(self):
        super(FrequencyResponsePlot, self).__init__()
        self.set_size_request(600, 300)
        self.measuredResponse = []
        self.targetCurve = []
        self.connect("draw", self.on_draw)

    def setMeasuredResponse(self, response):
        self.measuredResponse = response
        self.queue_draw()

    def setTargetCurve(self, params):
        self.targetCurve = sorted(
            [(float(frequency), float(amplitude))
             for frequency, amplitude in params],
            key=lambda point: point[0])
        self.queue_draw()

    def frequencyToX(self, frequency, left, width):
        frequency = max(20.0, min(frequency, 22050.0))
        return left + width * (math.log10(frequency / 20.0) /
                               math.log10(22050.0 / 20.0))

    def amplitudeToY(self, amplitude, top, height):
        amplitude = max(-40.0, min(amplitude, 20.0))
        return top + (20.0 - amplitude) * height / 60.0

    def drawGrid(self, context, left, top, width, height):
        context.set_line_width(1)
        context.set_source_rgb(0.8, 0.8, 0.8)
        for amplitude in (-40.0, -20.0, 0.0, 20.0):
            y = self.amplitudeToY(amplitude, top, height)
            context.move_to(left, y)
            context.line_to(left + width, y)
            context.stroke()
        for frequency in (20, 50, 100, 200, 500, 1000, 2000, 5000,
                          10000, 20000):
            x = self.frequencyToX(frequency, left, width)
            context.move_to(x, top)
            context.line_to(x, top + height)
            context.stroke()

    def drawResponse(self, context, response, left, top, width, height,
                     red, green, blue):
        if not response:
            return
        context.set_line_width(2)
        context.set_source_rgb(red, green, blue)
        firstPoint = True
        for frequency, amplitude in response:
            if frequency < 20.0 or frequency > 22050.0:
                continue
            x = self.frequencyToX(frequency, left, width)
            y = self.amplitudeToY(amplitude, top, height)
            if firstPoint:
                context.move_to(x, y)
                firstPoint = False
            else:
                context.line_to(x, y)
        context.stroke()

    def drawTargetCurve(self, context, left, top, width, height):
        if len(self.targetCurve) < 2:
            return
        context.set_line_width(3)
        context.set_source_rgb(0.0, 0.35, 0.8)
        firstPoint = True
        for frequency, amplitude in self.targetCurve:
            if frequency < 20.0:
                continue
            x = self.frequencyToX(frequency, left, width)
            y = self.amplitudeToY(amplitude, top, height)
            if firstPoint:
                context.move_to(x, y)
                firstPoint = False
            else:
                context.line_to(x, y)
        context.stroke()

    def on_draw(self, widget, context):
        width = widget.get_allocated_width()
        height = widget.get_allocated_height()
        left = 55
        top = 25
        plotWidth = max(1, width - left - 20)
        plotHeight = max(1, height - top - 40)

        context.set_source_rgb(1.0, 1.0, 1.0)
        context.paint()
        self.drawGrid(context, left, top, plotWidth, plotHeight)
        self.drawResponse(context, self.measuredResponse, left, top,
                          plotWidth, plotHeight, 0.8, 0.1, 0.1)
        self.drawTargetCurve(context, left, top, plotWidth, plotHeight)

        context.set_source_rgb(0.0, 0.0, 0.0)
        context.set_font_size(11)
        context.move_to(left, top - 8)
        context.show_text("Measured response (red), target curve (blue)")

def loadTargetCurveFile(targetCurveFile):
    pattern = re.compile("\n?(\d*\.?\d*)\s+(.*)\n?")
    curveValueArray = []

    with open(targetCurveFile) as fp:
        for line in fp:
            print("searching line:" + line)
            values = pattern.findall(line)
            print("found data:" + str(values))
            curveValueArray.append(values[0])
    return curveValueArray


def writeTargetCurveFile(targetCurveFile, data):
    '''
    enforce DRC curve expectations : The first line must have a frequency equal
    to 0, the last line must have a frequency equal to BCSampleRate / 2 . A
    post
    filter definition file must have the following format:'''
    data.sort()
    if data[0][0] != 0:
        data.insert(0, (0, -100.0))
    if data[-1][0] != 22050:
        data.append((22050, -100.0))
    with open(targetCurveFile, "w") as fp:
        for lineData in data:
            print("{:.2f} {:.2f}".format(lineData[0], lineData[1]), file=fp)


class LabeledEdit:
    def __init__(self, box, text, value, strDescription=None):
        label = Gtk.Label(text)
        box.add(label)
        self.entry = Gtk.Entry()
        if strDescription is not None:
            self.entry.set_tooltip_text(strDescription)
            label.set_tooltip_text(strDescription)
        self.entry.set_text(value)
        box.add(self.entry)
        newToolTip = Gtk.Tooltip()
        print(inspect.getdoc(newToolTip))
        # newToolTip.set_tip(self.entry, "some tooltip")


class AddDialog(Gtk.Dialog):
    params = []

    def __init__(self, parent, params=None):
        if None != params:
            self.params = params
        else:
            self.params = [(100, 0)]
        super(Gtk.Dialog, self).__init__()
        okBtn = self.add_button(Gtk.STOCK_OK, Gtk.ResponseType.OK)
        okBtn.connect("clicked", self.on_ok)
        self.set_default_size(150, 100)
        box = self.get_content_area()
        self.freqLE = LabeledEdit(box, "frequency", str(self.params[0][0]),
                                  "Frequency of the EQBand")
        self.gainLE = LabeledEdit(box, "Gain", str(self.params[0][1]),
                                  "Gain of the EQBand")
        self.show_all()

    def on_ok(self, param):
        self.params = [(float(self.freqLE.entry.get_text()),
                        float(self.gainLE.entry.get_text()))]


class EQGroupControl(Gtk.VBox):
    def __init__(self, frequency, amplitude, parent):
        super(Gtk.VBox, self).__init__(False)
        self.frequency = frequency
        self.parent = parent
        self.slider = Gtk.VScale()
        self.slider.set_range(-100, 0)
        self.slider.set_inverted(True)
        self.slider.set_value_pos(Gtk.PositionType.TOP)
        self.slider.set_size_request(100, 300)
        self.slider.set_value(amplitude)
        self.slider.connect("value_changed", self.on_amplitude_changed)
        self.labelFreq = Gtk.Label("f=" + str(frequency) + "Hz")
        remBtn = Gtk.Button("Remove")
        remBtn.connect("clicked", self.on_remove_band)
        self.add(self.slider)
        self.add(self.labelFreq)
        self.add(remBtn)
        self.show_all()

    def on_remove_band(self, param):
        self.parent.on_remove_band(self)

    def on_amplitude_changed(self, param):
        self.parent.on_eq_band_changed()

    def getAmplitude(self):
        return self.slider.get_value()

    def getFrequency(self):
        return float(self.frequency)


class EQControl():
    def __init__(self, targetCurveFile, parent, impRespFile=None,
                 channel=0):
        # self.set_title( "N Bands parametric EQ" )
        self.targetCurveFilename = targetCurveFile
        addBtn = self.uibuilder = Gtk.Builder()
        self.uibuilder.add_from_file(
            DependsWrapperImpl.find_plugin_file(parent, "DRCUI.glade"))
        self.dlg = self.uibuilder.get_object("EQDlg")
        addBtn = self.uibuilder.get_object("buttonAddEQBand")
        addBtn.connect("clicked", self.add_new_eq_band)
        closeBtn = self.uibuilder.get_object("button_CloseEQ")
        closeBtn.connect("clicked", self.on_Ok)
        saveTargetCurveButton = self.uibuilder.get_object(
            "saveTargetCurveButton")
        saveTargetCurveButton.connect("file-set", self.on_file_selected)
        data = loadTargetCurveFile(targetCurveFile)
        self.eqBox = self.uibuilder.get_object("EQBox")
        self.plot = FrequencyResponsePlot()
        self.eqBox.add(self.plot)
        if impRespFile is not None:
            params = DRCFileTool.LoadWaveFile(impRespFile)
            if channel >= params.numChannels:
                raise RuntimeError(
                    "impulse response file has no channel %d" % channel)
            response = calculateFrequencyResponse(
                params.data[channel], params.sampleRate)
            self.plot.setMeasuredResponse(response)
        self.rebuild_eq_controls(data)

    def getTargetCurveFile(self):
        return self.targetCurveFilename

    def on_file_selected(self, widget):
        self.targetCurveFilename = widget.get_filename()
        params = self.getEqParamListFromUI()
        # open file safe dialog and safe
        writeTargetCurveFile(self.targetCurveFilename, params)

    def rebuild_eq_controls(self, params):
        numEqBands = len(params)
        # remove all controls
        eqBandctrls = self.eqBox.get_children()
        print("children : ", len(eqBandctrls))
        for control in eqBandctrls:
            if control != self.plot:
                self.eqBox.remove(control)
        for i in range(0, numEqBands):
            self.eqBox.add(
                EQGroupControl(params[i][0], float(params[i][1]), self))
        self.eqBox.show_all()
        self.plot.setTargetCurve(params)

    def on_eq_band_changed(self):
        self.plot.setTargetCurve(self.getEqParamListFromUI())

    def getEqParamListFromUI(self):
        params = []
        eqBandctrls = self.eqBox.get_children()
        print("children : ", len(eqBandctrls))
        numBands = len(eqBandctrls)
        for i in range(0, numBands):
            control = eqBandctrls[i]
            params.append((control.getFrequency(), control.getAmplitude()))
            # update UI in case of loudnes adaptation
        print("num bands :", len(params))
        return params

    def add_new_eq_band(self, param):
        dlg = AddDialog(self)
        if dlg.run() == Gtk.ResponseType.OK:
            params = self.getEqParamListFromUI()
            frequency = dlg.params[0][0]
            if frequency <= 22050:
                print("params : " + str(params))
                params.append(dlg.params[0])
                print("params : " + str(params))
                params.sort(key=lambda tup: tup[0])
                self.rebuild_eq_controls(params)
            else:
                print("invalid frequency > 22050")
        dlg.destroy()

    def on_remove_band(self, eqbandCtrl):
        params = self.getEqParamListFromUI()
        numParams = len(params)
        param = None
        for i in range(0, numParams):
            print("checking : " + str(eqbandCtrl.frequency) + " for : " + str(
                params[i]))
            if eqbandCtrl.getFrequency() == params[i][0]:
                param = params[i]
                break
        print("attempt to remove : " + str(param))
        params.remove(param)
        self.rebuild_eq_controls(params)

    def on_Ok(self, param):
        self.dlg.response(Gtk.ResponseType.OK)
        self.dlg.set_visible(False)

    def run(self):
        print("running dlg...")
        return self.dlg.run()
