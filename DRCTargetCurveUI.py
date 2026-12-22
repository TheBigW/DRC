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
import os
import re
from bisect import bisect_left, bisect_right

import gi
from gi.repository import RB
from gi.repository import Gtk

from DependsWrapper import DependsWrapperImpl
import DRCFileTool


CHANNEL_COLORS = (
    (0.8, 0.1, 0.1),
    (0.1, 0.55, 0.1),
    (0.85, 0.45, 0.0),
    (0.55, 0.1, 0.65),
    (0.1, 0.45, 0.65),
)
CORRECTED_CHANNEL_COLORS = (
    (0.35, 0.0, 0.0),
    (0.0, 0.30, 0.0),
    (0.45, 0.20, 0.0),
    (0.30, 0.0, 0.40),
    (0.0, 0.25, 0.40),
)
CHANNEL_NAMES = ("red", "green", "orange", "purple", "teal")
CORRECTED_CHANNEL_NAMES = (
    "dark red", "dark green", "dark orange", "dark purple", "dark teal")


def _fft(data, inverse=False):
    fftData = list(data)
    fftSize = len(fftData)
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
        angle = (2.0 if inverse else -2.0) * math.pi / length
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

    if inverse:
        return [value / fftSize for value in fftData]
    return fftData


def convolve(first, second):
    if not first or not second:
        return []

    fftSize = 1 << (len(first) + len(second) - 2).bit_length()
    firstData = [complex(sample, 0.0) for sample in first]
    secondData = [complex(sample, 0.0) for sample in second]
    firstData.extend([0j] * (fftSize - len(firstData)))
    secondData.extend([0j] * (fftSize - len(secondData)))

    firstSpectrum = _fft(firstData)
    secondSpectrum = _fft(secondData)
    product = [
        firstValue * secondValue
        for firstValue, secondValue in zip(firstSpectrum, secondSpectrum)
    ]
    result = _fft(product, inverse=True)
    return [value.real for value in result[:len(first) + len(second) - 1]]


def calculateRawFrequencyResponse(impulse, sampleRate):
    if len(impulse) == 0 or sampleRate <= 0:
        return []

    fftSize = 1 << (len(impulse) - 1).bit_length()
    fftData = [complex(sample, 0.0) for sample in impulse]
    fftData.extend([0j] * (fftSize - len(fftData)))
    fftData = _fft(fftData)

    response = []
    for binIndex in range(fftSize // 2 + 1):
        frequency = binIndex * sampleRate / fftSize
        magnitude = abs(fftData[binIndex])
        if magnitude > 0:
            response.append((frequency, 20.0 * math.log10(magnitude)))
        else:
            response.append((frequency, -200.0))

    return response


def calculateFrequencyResponse(impulse, sampleRate):
    response = calculateRawFrequencyResponse(impulse, sampleRate)
    audibleResponse = [
        value for value in response
        if 20.0 <= value[0] <= sampleRate / 2.0
    ]
    if not audibleResponse:
        return response
    referenceLevel = max(value[1] for value in audibleResponse)
    return [(frequency, db - referenceLevel)
            for frequency, db in response]


def calculateConvolvedResponses(measuredChannels, filterChannels,
                                sampleRate):
    if len(filterChannels) < len(measuredChannels):
        raise RuntimeError(
            "selected filter has fewer channels than the impulse response")

    return [
        calculateFrequencyResponse(
            convolve(impulse, filterChannels[channel]), sampleRate)
        for channel, impulse in enumerate(measuredChannels)
    ]


def calculateConvolvedRawResponses(measuredChannels, filterChannels,
                                   sampleRate):
    if len(filterChannels) < len(measuredChannels):
        raise RuntimeError(
            "selected filter has fewer channels than the impulse response")

    return [
        calculateRawFrequencyResponse(
            convolve(impulse, filterChannels[channel]), sampleRate)
        for channel, impulse in enumerate(measuredChannels)
    ]


def estimateResponseLevel(responses):
    levels = [
        amplitude
        for response in responses
        for frequency, amplitude in response
        if 20.0 <= frequency <= 22050.0
    ]
    return max(levels) if levels else None


def estimateAverageResponseLevel(responses):
    levels = [
        amplitude
        for response in responses
        for frequency, amplitude in response
        if 100.0 <= frequency <= 10000.0
    ]
    return sum(levels) / len(levels) if levels else None


def smoothFrequencyResponse(response, octaveDivisions):
    if octaveDivisions <= 0 or len(response) < 2:
        return list(response)

    frequencies = [point[0] for point in response]
    amplitudes = [point[1] for point in response]
    cumulative = [0.0]
    for amplitude in amplitudes:
        cumulative.append(cumulative[-1] + amplitude)

    halfWidth = 2.0 ** (1.0 / (2.0 * octaveDivisions))
    smoothed = []
    for frequency in frequencies:
        first = bisect_left(frequencies, frequency / halfWidth)
        last = bisect_right(frequencies, frequency * halfWidth)
        count = last - first
        average = (cumulative[last] - cumulative[first]) / count
        smoothed.append((frequency, average))
    return smoothed


class FrequencyResponsePlot(Gtk.DrawingArea):
    def __init__(self):
        super(FrequencyResponsePlot, self).__init__()
        self.set_size_request(600, 300)
        self.measuredResponses = []
        self.correctedResponses = []
        self.targetCurve = []
        self.targetCurveLevelOffset = 0.0
        self.maxAmplitude = 20.0
        self.maxFrequency = 22050.0
        self.connect("draw", self.on_draw)

    def setMeasuredResponse(self, response):
        self.setMeasuredResponses([(0, response)])

    def setMeasuredResponses(self, responses):
        self.measuredResponses = responses
        responseLevel = estimateResponseLevel(
            [response for channel, response in responses])
        self.maxAmplitude = (
            responseLevel + 5.0 if responseLevel is not None else 20.0)
        self.queue_draw()

    def setCorrectedResponses(self, responses):
        self.correctedResponses = responses
        self.queue_draw()

    def setSampleRate(self, sampleRate):
        self.maxFrequency = max(20.0001, sampleRate / 2.0)
        self.queue_draw()

    def setTargetCurve(self, params):
        self.targetCurve = sorted(
            [(float(frequency), float(amplitude))
             for frequency, amplitude in params],
            key=lambda point: point[0])
        self.queue_draw()

    def setTargetCurveLevel(self, responseLevel):
        if responseLevel is None or not self.targetCurve:
            self.targetCurveLevelOffset = 0.0
        else:
            targetCurveLevel = max(
                amplitude for frequency, amplitude in self.targetCurve)
            self.targetCurveLevelOffset = responseLevel - targetCurveLevel
        self.queue_draw()

    def frequencyToX(self, frequency, left, width):
        frequency = max(20.0, min(frequency, self.maxFrequency))
        return left + width * (math.log10(frequency / 20.0) /
                               math.log10(self.maxFrequency / 20.0))

    def amplitudeToY(self, amplitude, top, height):
        minimumAmplitude = self.maxAmplitude - 60.0
        amplitude = max(minimumAmplitude, min(amplitude, self.maxAmplitude))
        return top + (self.maxAmplitude - amplitude) * height / 60.0

    def drawGrid(self, context, left, top, width, height):
        context.set_line_width(1)
        context.set_source_rgb(0.8, 0.8, 0.8)
        amplitudeLevels = (
            self.maxAmplitude - 60.0,
            self.maxAmplitude - 40.0,
            self.maxAmplitude - 20.0,
            self.maxAmplitude,
        )
        for amplitude in amplitudeLevels:
            y = self.amplitudeToY(amplitude, top, height)
            context.move_to(left, y)
            context.line_to(left + width, y)
            context.stroke()
        frequencies = [20, 50, 100, 200, 500, 1000, 2000, 5000, 10000,
                       20000]
        if self.maxFrequency > 20000:
            frequencies.append(self.maxFrequency)
        for frequency in frequencies:
            x = self.frequencyToX(frequency, left, width)
            context.move_to(x, top)
            context.line_to(x, top + height)
            context.stroke()

        context.set_source_rgb(0.0, 0.0, 0.0)
        context.set_font_size(10)
        for amplitude in amplitudeLevels:
            y = self.amplitudeToY(amplitude, top, height)
            context.move_to(left - 34, y + 4)
            context.show_text("{:.0f}".format(amplitude))
        for frequency in frequencies:
            x = self.frequencyToX(frequency, left, width)
            context.move_to(x - 10, top + height + 16)
            label = "{:.0f}".format(frequency)
            if frequency >= 1000:
                label = "{:.0f}k".format(frequency / 1000.0)
            context.show_text(label)

    def drawResponse(self, context, response, left, top, width, height,
                     red, green, blue, dashed=False):
        if not response:
            return
        context.set_line_width(2)
        context.set_source_rgb(red, green, blue)
        if dashed:
            context.set_dash([6, 4])
        firstPoint = True
        for frequency, amplitude in response:
            if frequency < 20.0 or frequency > self.maxFrequency:
                continue
            x = self.frequencyToX(frequency, left, width)
            y = self.amplitudeToY(amplitude, top, height)
            if firstPoint:
                context.move_to(x, y)
                firstPoint = False
            else:
                context.line_to(x, y)
        context.stroke()
        if dashed:
            context.set_dash([])

    def drawTargetCurve(self, context, left, top, width, height):
        if len(self.targetCurve) < 2:
            return
        context.set_line_width(3)
        context.set_source_rgb(0.0, 0.35, 0.8)
        firstPoint = True
        for frequency, amplitude in self.targetCurve:
            x = self.frequencyToX(frequency, left, width)
            y = self.amplitudeToY(
                amplitude + self.targetCurveLevelOffset, top, height)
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
        legendParts = []
        for channel, response in self.measuredResponses:
            color = CHANNEL_COLORS[channel % len(CHANNEL_COLORS)]
            self.drawResponse(context, response, left, top,
                              plotWidth, plotHeight, *color)
            legendParts.append(
                "Channel {} ({})".format(
                    channel + 1,
                    CHANNEL_NAMES[channel % len(CHANNEL_NAMES)]))
        for channel, response in self.correctedResponses:
            color = CORRECTED_CHANNEL_COLORS[
                channel % len(CORRECTED_CHANNEL_COLORS)]
            self.drawResponse(context, response, left, top,
                              plotWidth, plotHeight, *color, dashed=True)
            legendParts.append(
                "Channel {} corrected ({})".format(
                    channel + 1,
                    CORRECTED_CHANNEL_NAMES[
                        channel % len(CORRECTED_CHANNEL_NAMES)]))
        self.drawTargetCurve(context, left, top, plotWidth, plotHeight)

        context.set_source_rgb(0.0, 0.0, 0.0)
        context.set_font_size(11)
        context.move_to(left, top - 8)
        legend = ", ".join(legendParts)
        if legend:
            legend += "; "
        context.show_text(legend + "target curve (blue)")

        context.set_font_size(11)
        context.move_to(left + plotWidth / 2 - 45, top + plotHeight + 38)
        context.show_text("Frequency (Hz)")
        context.save()
        context.rotate(-math.pi / 2)
        context.move_to(-(top + plotHeight / 2 + 40), 14)
        context.show_text("Amplitude (dB)")
        context.restore()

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
                 channel=0, filterFile=None):
        # self.set_title( "N Bands parametric EQ" )
        self.targetCurveFilename = targetCurveFile
        addBtn = self.uibuilder = Gtk.Builder()
        self.uibuilder.add_from_file(
            DependsWrapperImpl.find_plugin_file(parent, "DRCUI.glade"))
        self.dlg = self.uibuilder.get_object("EQDlg")
        self.impRespParams = None
        self.channelResponses = []
        self.correctedChannelResponses = []
        self.showCorrectedResponses = False
        self.smoothingDivisions = 12
        self.filterFilename = filterFile
        self.targetCurveResponseLevel = None
        addBtn = self.uibuilder.get_object("buttonAddEQBand")
        addBtn.connect("clicked", self.add_new_eq_band)
        closeBtn = self.uibuilder.get_object("button_CloseEQ")
        closeBtn.connect("clicked", self.on_Ok)
        calculateCorrectedBtn = self.uibuilder.get_object(
            "buttonCalculateCorrectedResult")
        calculateCorrectedBtn.connect(
            "clicked", self.on_calculate_corrected_result)
        calculateCorrectedBtn.set_sensitive(
            bool(filterFile and os.path.isfile(filterFile)))
        saveTargetCurveButton = self.uibuilder.get_object(
            "saveTargetCurveButton")
        saveTargetCurveButton.connect("file-set", self.on_file_selected)
        data = loadTargetCurveFile(targetCurveFile)
        self.eqBox = self.uibuilder.get_object("EQBox")
        self.plotContainer = Gtk.VBox()
        controlsBox = Gtk.HBox()
        controlsBox.add(Gtk.Label("Channels:"))
        self.channelSelector = Gtk.ComboBoxText()
        controlsBox.add(self.channelSelector)
        controlsBox.add(Gtk.Label("Smoothing:"))
        self.smoothingSelector = Gtk.ComboBoxText()
        controlsBox.add(self.smoothingSelector)
        self.plotContainer.add(controlsBox)
        self.plot = FrequencyResponsePlot()
        self.plotContainer.add(self.plot)
        self.eqBox.add(self.plotContainer)
        if impRespFile is not None:
            self.impRespParams = DRCFileTool.LoadWaveFile(impRespFile)
            if channel >= self.impRespParams.numChannels:
                raise RuntimeError(
                    "impulse response file has no channel %d" % channel)
            self.plot.setSampleRate(self.impRespParams.sampleRate)
            self.channelResponses = [
                calculateRawFrequencyResponse(
                    impulse, self.impRespParams.sampleRate)
                for impulse in self.impRespParams.data
            ]
            self.populate_channel_selector(channel)
        self.populate_smoothing_selector()
        self.rebuild_eq_controls(data)
        self.update_measured_responses()

    def populate_channel_selector(self, selectedChannel):
        self.channelSelector.append("all", "All channels")
        for channel in range(self.impRespParams.numChannels):
            self.channelSelector.append(
                str(channel), "Channel {}".format(channel + 1))
        self.channelSelector.set_active_id(str(selectedChannel))
        self.channelSelector.connect(
            "changed", self.on_channel_selection_changed)

    def populate_smoothing_selector(self):
        smoothingOptions = (
            ("0", "No smoothing"),
            ("12", "1/12 octave"),
            ("6", "1/6 octave"),
            ("3", "1/3 octave"),
            ("2", "1/2 octave"),
            ("1", "1 octave"),
        )
        for optionId, label in smoothingOptions:
            self.smoothingSelector.append(optionId, label)
        self.smoothingSelector.set_active_id("12")
        self.smoothingSelector.connect(
            "changed", self.on_smoothing_selection_changed)

    def on_channel_selection_changed(self, selector):
        self.update_measured_responses()

    def on_smoothing_selection_changed(self, selector):
        optionId = selector.get_active_id()
        self.smoothingDivisions = int(optionId) if optionId else 0
        self.update_measured_responses()

    def on_calculate_corrected_result(self, widget):
        try:
            filterParams = DRCFileTool.LoadWaveFile(
                self.filterFilename, self.impRespParams.sampleRate)
            if not filterParams.data:
                raise RuntimeError("selected filter has no channels")

            correctedResponses = calculateConvolvedRawResponses(
                self.impRespParams.data, filterParams.data,
                self.impRespParams.sampleRate)
            self.correctedChannelResponses = correctedResponses
            self.showCorrectedResponses = True
            self.update_measured_responses()
        except (OSError, RuntimeError, ValueError, TypeError) as error:
            dlg = Gtk.MessageDialog(
                self.dlg, Gtk.DialogFlags.MODAL, Gtk.MessageType.WARNING,
                Gtk.ButtonsType.CLOSE, str(error))
            dlg.run()
            dlg.destroy()

    def update_measured_responses(self):
        if self.impRespParams is None:
            return
        selectedChannel = self.channelSelector.get_active_id()
        if selectedChannel == "all":
            channels = range(self.impRespParams.numChannels)
        elif selectedChannel is not None:
            channels = [int(selectedChannel)]
        else:
            channels = []

        responses = []
        correctedResponses = []
        responseLevels = []
        for channel in channels:
            response = self.channelResponses[channel]
            responseLevels.append(response)
            if self.smoothingDivisions:
                response = smoothFrequencyResponse(
                    response, self.smoothingDivisions)
            responses.append((channel, response))
            if self.showCorrectedResponses:
                correctedResponse = self.correctedChannelResponses[channel]
                responseLevels[-1] = correctedResponse
                if self.smoothingDivisions:
                    correctedResponse = smoothFrequencyResponse(
                        correctedResponse, self.smoothingDivisions)
                correctedResponses.append((channel, correctedResponse))
        self.plot.setMeasuredResponses(responses)
        self.plot.setCorrectedResponses(correctedResponses)
        if self.showCorrectedResponses:
            self.targetCurveResponseLevel = estimateResponseLevel(
                responseLevels)
        else:
            self.targetCurveResponseLevel = estimateAverageResponseLevel(
                responseLevels)
        self.plot.setTargetCurveLevel(self.targetCurveResponseLevel)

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
            if isinstance(control, EQGroupControl):
                self.eqBox.remove(control)
        for i in range(0, numEqBands):
            self.eqBox.add(
                EQGroupControl(params[i][0], float(params[i][1]), self))
        self.eqBox.show_all()
        self.plot.setTargetCurve(params)
        self.plot.setTargetCurveLevel(self.targetCurveResponseLevel)

    def on_eq_band_changed(self):
        self.plot.setTargetCurve(self.getEqParamListFromUI())
        self.plot.setTargetCurveLevel(self.targetCurveResponseLevel)

    def getEqParamListFromUI(self):
        params = []
        eqBandctrls = self.eqBox.get_children()
        print("children : ", len(eqBandctrls))
        numBands = len(eqBandctrls)
        for i in range(0, numBands):
            control = eqBandctrls[i]
            if isinstance(control, EQGroupControl):
                params.append(
                    (control.getFrequency(), control.getAmplitude()))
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
