# DRCUi.py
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
import os
import datetime
import math
import subprocess
from statistics import median

import gi
from gi.repository import Gtk
from gi.repository import RB

from DependsWrapper import DependsWrapperImpl

from DRCConfig import DRCConfig
from MeasureQADlg import MeasureQADlg
from MeasureQADlg import MeasureQARetVal
from TargetCurveDlg import TargetCurveDlg
from ChannelSelDlg import ChanelSelDlg
from PORCCfgDlg import PORCCfgDlg
from DRCCfgDlg import DRCCfgDlg
from ImpRespDlg import ImpRespDlg
from alsaTools import InputVolumeProcess, AlsaDevices, AlsaDevice
import alsaTools

import DRCFileTool

class DRCDlg:
    def initUI(self):
        aCfg = DRCConfig()
        self.uibuilder = Gtk.Builder()
        self.uibuilder.add_from_file(
            DependsWrapperImpl.find_plugin_file(self.parent, "DRCUI.glade"))
        self.dlg = self.uibuilder.get_object("DRCDlg")
        self.dlg.connect("close", self.on_close)
        self.filechooserbtn = self.uibuilder.get_object(
            "drcfilterchooserbutton")
        wavFileFilter = Gtk.FileFilter()
        wavFileFilter.set_name("WAV files (*.wav)")
        wavFileFilter.add_pattern("*.wav")
        irsFileFilter = Gtk.FileFilter()
        irsFileFilter.set_name("IRS files (*.irs)")
        irsFileFilter.add_pattern("*.irs")
        allFilesFilter = Gtk.FileFilter()
        allFilesFilter.set_name("All files")
        allFilesFilter.add_pattern("*")
        self.filechooserbtn.add_filter(wavFileFilter)
        self.filechooserbtn.add_filter(irsFileFilter)
        self.filechooserbtn.add_filter(allFilesFilter)
        self.filechooserbtn.set_filter(wavFileFilter)
        if os.path.isfile(aCfg.filterFile):
            self.filechooserbtn.set_filename(aCfg.filterFile)
        else:
            self.filechooserbtn.set_current_folder(self.getFilterResultsDir())

        self.filechooserbtn.connect("file-set", self.on_file_selected)
        self.entrySweepDuration = self.uibuilder.get_object(
            "entrySweepDuration")
        self.entrySweepDuration.set_text(str(aCfg.sweepDuration))

        self.progressbarInputVolume = self.uibuilder.get_object(
            "progressbarInputVolume")

        self.alsaPlayHardwareCombo = self.uibuilder.get_object("comboOutput")
        self.alsaRecHardwareCombo = self.uibuilder.get_object("comboRecord")
        self.comboSampleRate = self.uibuilder.get_object("comboSampleRate")

        self.execMeasureBtn = self.uibuilder.get_object("buttonMeassure")
        self.execMeasureBtn.connect("clicked", self.on_execMeasure)

        self.alsaDevices = AlsaDevices()
        alsaTools.fillComboFromDeviceList(self.alsaPlayHardwareCombo,
                                self.alsaDevices.alsaPlayDevs,
                                aCfg.playHardwareIndex)
        alsaTools.fillComboFromDeviceList(self.alsaRecHardwareCombo,
                                self.alsaDevices.alsaRecDevs,
                                aCfg.recHardwareIndex)
        self.alsaRecHardwareCombo.connect("changed", self.on_recDeviceChanged)
        self.comboInputChanel = self.uibuilder.get_object("comboInputChanel")
        self.comboInputChanel.set_active(aCfg.recHardwareChannelIndex)
        # fill the number of input channels
        self.updateRecDeviceInfo()
        self.comboInputChanel.connect("changed", self.on_InputChanelChanged)

        calcDRCBtn = self.uibuilder.get_object("buttonCalculateFilter")
        self.calculateFilterButton = calcDRCBtn
        calcDRCBtn.connect("clicked", self.on_calculateDRC)

        slider = self.uibuilder.get_object("scaleSweepAmplitude")
        slider.set_range(0.1, 1)
        slider.set_value_pos(Gtk.PositionType.TOP)
        self.sweep_level = aCfg.recordGain
        slider.set_value(self.sweep_level)
        slider.connect("value_changed", self.slider_changed)

        apply_closeBtn = self.uibuilder.get_object("apply_closeBtn")
        apply_closeBtn.connect("clicked", self.on_apply_settings)

        cancel_closeBtn = self.uibuilder.get_object("cancelButton")
        cancel_closeBtn.connect("clicked", self.on_Cancel)

        self.buttonSetImpRespFile = self.uibuilder.get_object(
            "buttonSetImpRespFile")

        self.buttonSetImpRespFile.connect("clicked", self.on_setImpRespFiles)

        self.comboDRC = self.uibuilder.get_object("combo_drc_type")
        self.cfgDRCButton = self.uibuilder.get_object("cfgDRCButton")
        self.cfgDRCButton.connect("clicked", self.on_cfgDRC)
        self.comboDRC.append_text("DRC")
        self.comboDRC.append_text("PORC")
        self.comboDRC.set_active(0)
        self.comboDRC.connect("changed", self.on_DRCTypeChanged)
        self.on_DRCTypeChanged(self.comboDRC)
        self.drcCfgDlg = DRCCfgDlg(self.parent)
        self.porcCfgDlg = PORCCfgDlg(self.parent)
        self.channelSelDlg = ChanelSelDlg(self.parent)
        self.impRespDlg = ImpRespDlg(self, self.getMeasureResultsDir())
        self.targetCurveDlg = TargetCurveDlg(self.parent)

        self.exec_2ChannelMeasure = self.uibuilder.get_object(
            "checkbutton_2ChannelMeasure")
        self.exec_2ChannelMeasure.set_sensitive(True)

        self.spinbutton_NumChannels = self.uibuilder.get_object(
            "spinbutton_NumChannels")

        self.notebook = self.uibuilder.get_object("notebook1")
        self.volumeUpdateBlocked = False
        self.mode = None
        self.inputVolumeUpdate = InputVolumeProcess(
            self.progressbarInputVolume)
        self.comboboxFIRFilterMode = self.uibuilder.get_object(
            "comboboxFIRFilterMode")
        self.comboboxFIRFilterMode.set_active(aCfg.FIRFilterMode)
        self.comboboxFIRFilterMode.connect("changed",
            self.on_FIRFilterModeChanged)

        self.targetCurveButton = self.uibuilder.get_object(
            "buttonTargetCurve")
        self.targetCurveButton.connect("clicked", self.on_EditTargetCurve)
        self.updateMeasurementDependentButtons()

    def __init__(self, parent):
        self.parent = parent

    def on_EditTargetCurve(self, button):
        if not self.impRespDlg.getImpRespFiles():
            return
        impRespFile = self.impRespDlg.getImpRespFiles()[0].fileName
        self.targetCurveDlg.setImpRespFile(impRespFile)
        self.targetCurveDlg.setFilterFile(
            self.filechooserbtn.get_filename())
        self.targetCurveDlg.run()

    def startInputVolumeUpdate(self, channel=None):
        if channel is None:
            channel = self.comboInputChanel.get_active_text()
        if not self.volumeUpdateBlocked:
            self.inputVolumeUpdate.start(self.getAlsaRecordHardwareString(),
                                         channel, self.mode)

    def on_setImpRespFiles(self, button):
        self.impRespDlg.run()
        self.updateMeasurementDependentButtons()

    def updateMeasurementDependentButtons(self):
        measurementLoaded = bool(self.impRespDlg.getImpRespFiles())
        tooltip = None
        if not measurementLoaded:
            tooltip = "Load a measurement / impulse response first"
        for button in (self.calculateFilterButton, self.targetCurveButton):
            button.set_sensitive(measurementLoaded)
            button.set_tooltip_text(tooltip)

    def on_InputChanelChanged(self, combo):
        self.startInputVolumeUpdate(combo.get_active_text())

    def getAlsaPlayHardwareString(self):
        alsHardwareSelIndex = self.alsaPlayHardwareCombo.get_active()
        alsaPlayHw="hw:0,0"
        if len(self.alsaDevices.alsaPlayDevs) > alsHardwareSelIndex:
            alsaPlayHw = self.alsaDevices.alsaPlayDevs[alsHardwareSelIndex].alsaHW
        else:
            print( "getAlsaPlayHardwareString:!!!!no recording device found!!!! : ", numAlsaRecDev, alsHardwareSelIndex )

        return alsaPlayHw

    def getAlsaRecordHardwareString(self):
        alsHardwareSelIndex = int(self.alsaRecHardwareCombo.get_active())
        alsaRecHw="hw:0,0"
        numAlsaRecDev = int(len(self.alsaDevices.alsaRecDevs))
        if numAlsaRecDev > alsHardwareSelIndex:
            alsaRecHw = self.alsaDevices.alsaRecDevs[alsHardwareSelIndex].alsaHW
        else:
            print( "getAlsaRecordHardwareString:!!!!no recording device found!!!! : ", numAlsaRecDev, alsHardwareSelIndex )
        return alsaRecHw

    def updateRecDeviceInfo(self):
        self.comboInputChanel.remove_all()
        self.volumeUpdateBlocked = True
        alsHardwareSelIndex = self.alsaRecHardwareCombo.get_active()
        currAlsaDev = "hw:0,0"
        if len(self.alsaDevices.alsaRecDevs) > alsHardwareSelIndex:
            currAlsaDev = self.alsaDevices.alsaRecDevs[alsHardwareSelIndex]
            currAlsaDev.loadDeviceInfo()
            for chanel in range(0, currAlsaDev.MaxChannel):
                self.comboInputChanel.append_text(str(chanel+1))

            self.comboInputChanel.set_active(0)
            self.comboSampleRate.remove_all()
            all_rates = [44100,48000,96000,192000]
            for rate in all_rates:
                if rate >= currAlsaDev.MinRate and rate <=  currAlsaDev.MaxRate:
                    self.comboSampleRate.append_text(str(rate))
            self.comboSampleRate.set_active(0)
            self.volumeUpdateBlocked = False
        else:
            print( "!!!!updateRecDeviceInfo:no recording device found!!!! : ", numAlsaRecDev, alsHardwareSelIndex )


    def on_recDeviceChanged(self, combo):
        self.updateRecDeviceInfo()

    def on_cfgDRC(self, button):
        drcMethod = self.comboDRC.get_active_text()
        if drcMethod == "DRC":
            self.drcCfgDlg.run()
        else:
            self.porcCfgDlg.run()

    def on_DRCTypeChanged(self, combo):
        drcMethod = combo.get_active_text()
        if drcMethod == "DRC":
            self.cfgDRCButton.set_label("configure DRC")
        else:
            self.cfgDRCButton.set_label("configure PORC")
            drcScript = [DependsWrapperImpl.find_plugin_file(self.parent, "calcFilterDRC")]
            pluginPath = os.path.dirname(os.path.abspath(drcScript[0]))
            porcTargetCurve = pluginPath + "/porc/data/tact30f.txt"
            if not os.path.exists(porcTargetCurve):
                print("installing PORC")
                installScript = DependsWrapperImpl.find_plugin_file(self.parent, 
                                                    "installPORC.sh")
                pluginPath = os.path.dirname(installScript)
                porcInstCommand = "xterm -e " + installScript + " " + \
                                  pluginPath
                subprocess.call(porcInstCommand, shell=True)

    def slider_changed(self, hscale):
        self.sweep_level = hscale.get_value()

    def set_filter(self):
        DrcFilename = self.filechooserbtn.get_filename()
        self.parent.updateFilter(DrcFilename)

    def on_file_selected(self, widget):
        filterFile = widget.get_filename()
        if os.path.isfile(filterFile):
            self.saveSettings()

    def saveSettings(self):
        aCfg = DRCConfig()
        aCfg.filterFile = self.filechooserbtn.get_filename()
        aCfg.recordGain = self.sweep_level
        aCfg.sweepDuration = int(self.entrySweepDuration.get_text())
        aCfg.FIRFilterMode = self.comboboxFIRFilterMode.get_active()
        aCfg.playHardwareIndex = self.alsaPlayHardwareCombo.get_active()
        aCfg.recHardwareIndex = self.alsaRecHardwareCombo.get_active()
        aCfg.recHardwareChannelIndex = self.comboInputChanel.get_active()
        fileExt = os.path.splitext(aCfg.filterFile)[-1].lower()
        print(("ext = " + fileExt))
        if fileExt not in (".wav", ".irs"):
            if self.channelSelDlg.run() == Gtk.ResponseType.OK:
                aCfg.numFilterChanels = self.channelSelDlg.getNumChannels()
        aCfg.save()

    def on_apply_settings(self, some_param):
        self.saveSettings()
        self.dlg.set_visible(False)

    def updateBruteFIRCfg(self, enable):
        updateBruteFIRScript = [DependsWrapperImpl.find_plugin_file(self.parent, "updateBruteFIRCfg")]
        if enable is True:
            self.comboboxFIRFilterMode.set_active(2)
            updateBruteFIRScript.append(self.getAlsaPlayHardwareString())
            updateBruteFIRScript.append(self.filechooserbtn.get_filename())
        print('create bruteFIRConfig and start/install bruteFIR')
        updateBruteFIRCommand = "xterm -e " + " ".join(updateBruteFIRScript)
        subprocess.call(updateBruteFIRCommand, shell=True)

    def on_applyFilterBruteFIR(self):
        self.updateBruteFIRCfg(True)
        self.saveSettings()
        self.set_filter()

    def on_applyFilterGST(self):
        self.comboboxFIRFilterMode.set_active(1)
        self.saveSettings()
        self.set_filter()
        self.updateBruteFIRCfg(False)

    def disableFiltering(self):
        self.comboboxFIRFilterMode.set_active(0)
        self.saveSettings()
        self.set_filter()
        self.updateBruteFIRCfg(False)

    def on_FIRFilterModeChanged(self, some_param):
        FIRFilterMode = self.comboboxFIRFilterMode.get_active()
        if FIRFilterMode is 0:
            self.disableFiltering()
        elif FIRFilterMode is 1:
            self.on_applyFilterGST()
        else:
            self.on_applyFilterBruteFIR()

    def getMeasureResultsDir(self):
        cachedir = RB.user_cache_dir() + "/DRC"
        measureResultsDir = cachedir + "/MeasureResults"
        if not os.path.exists(measureResultsDir):
            os.makedirs(measureResultsDir)
        return measureResultsDir

    def on_execMeasure(self, param):
        self.inputVolumeUpdate.stop()

        # TODO: make the measure script output the volume and parse from
        # there during measurement
        scriptName = DependsWrapperImpl.find_plugin_file(self.parent, "measure1Channel")
        #create new folder for this complete measurement
        strResultsDir = self.getMeasureResultsDir() + "/" +\
                        datetime.datetime.now().strftime("%Y%m%d%H%M%S_") + \
                        str(self.entrySweepDuration.get_text())
        os.makedirs(strResultsDir)
        raw_sweep_file_base_name = "/tmp/msrawsweep.pcm"
        raw_sweep_recorded_base_name = "/tmp/msrecsweep0.pcm"
        evalDlg = MeasureQADlg(self.parent, raw_sweep_file_base_name,
                           raw_sweep_recorded_base_name, self.sweep_level)
        iterLoopMeasure = 0
        acquiredImpResFiles = []
        while(True):
            impOutputFile = strResultsDir + "/" + str(iterLoopMeasure) + ".wav"
            # execute measure script to generate filters
            commandLine = [scriptName, str(self.sweep_level),
                       self.getAlsaRecordHardwareString(),
                       self.getAlsaPlayHardwareString(),
                       "10",
                       "22050",
                       str(self.entrySweepDuration.get_text()),
                       impOutputFile,
                       self.comboInputChanel.get_active_text(),
                       str(self.exec_2ChannelMeasure.get_active()),
                       str(int(self.spinbutton_NumChannels.get_value())),
                       str(self.comboSampleRate.get_active_text())]
            p = subprocess.Popen(commandLine, 0, None, None, subprocess.PIPE,
                             subprocess.PIPE)
            (out, err) = p.communicate()
            print(("output from measure script : " + str(out) + " error : "
                + str(None)))
            # quality check:sweep file and measured result
            evalDlg.setImpRespFileName(impOutputFile)
            evalDlg.run()
            iterLoopMeasure += 1
            if evalDlg.Result == MeasureQARetVal.Reject:
                continue
            acquiredImpResFiles.append(evalDlg.impRespFile)
            if evalDlg.Result == MeasureQARetVal.Done:
                break
        self.impRespDlg.removeAll()
        self.impRespDlg.setFiles(acquiredImpResFiles)
        self.updateMeasurementDependentButtons()
        self.notebook.next_page()

    def changeCfgParamDRC(self, bufferStr, changeArray):
        newBuff = bufferStr
        for i in range(0, len(changeArray)):
            changeParams = changeArray[i]
            searchStr = changeParams[0] + " = "
            paramStart = bufferStr.find(searchStr)
            if paramStart > -1:
                paramEnd = bufferStr.find("\n", paramStart)
                if paramEnd > -1:
                    newBuff = bufferStr[0:paramStart + len(searchStr)] + \
                              changeParams[1] + bufferStr[
                                                paramEnd:len(bufferStr)]
            bufferStr = newBuff
        return newBuff

    def getTmpCfgDir(self):
        cachedir = RB.user_cache_dir() + "/DRC"
        tmpCfgDir = cachedir + "/TmpDRCCfg"
        if not os.path.exists(tmpCfgDir):
            os.makedirs(tmpCfgDir)
        return tmpCfgDir

    def prepareDRC(self, impRespFile, filterResultFile, targetCurveFile):
        drcScript = [DependsWrapperImpl.find_plugin_file(self.parent, "calcFilterDRC")]
        drcCfgFileName = os.path.basename(self.drcCfgDlg.getBaseCfg())
        print(("drcCfgBaseName : " + drcCfgFileName))
        drcCfgSrcFile = self.drcCfgDlg.getBaseCfg()
        drcCfgDestFile = self.getTmpCfgDir() + "/" + drcCfgFileName
        drcScript.append(drcCfgDestFile)
        print(("drcCfgDestFile : " + drcCfgDestFile))
        # update filter file
        srcDrcCfgFile = open(drcCfgSrcFile, "r")
        srcData = srcDrcCfgFile.read()
        micCalFile = self.drcCfgDlg.getMicCalibrationFile()
        normMethod = self.drcCfgDlg.getNormMethod()
        changeCfgFileArray = [["BCInFile", impRespFile],
                              ["PSPointsFile",
                                targetCurveFile],
                              ["PSNormType", normMethod]
                             ]
        if micCalFile is not None:
            changeCfgFileArray.append(["MCFilterType", "M"])
            changeCfgFileArray.append(["MCPointsFile", micCalFile])
        else:
            changeCfgFileArray.append(["MCFilterType", "N"])
        destData = self.changeCfgParamDRC(srcData, changeCfgFileArray)
        destDrcCfgFile = open(drcCfgDestFile, "w")
        destDrcCfgFile.write(destData)
        destDrcCfgFile.close()
        return drcScript

    def showMsgBox(self, msg):
        dlg = Gtk.MessageDialog(self.dlg, Gtk.DialogFlags.MODAL,
                                Gtk.MessageType.INFO, Gtk.ButtonsType.CLOSE,
                                msg)
        dlg.run()
        dlg.destroy()

    def showWarning(self, msg):
        dlg = Gtk.MessageDialog(self.dlg, Gtk.DialogFlags.MODAL,
                                Gtk.MessageType.WARNING,
                                Gtk.ButtonsType.CLOSE, msg)
        self.makeDialogTextSelectable(dlg)
        dlg.run()
        dlg.destroy()

    def makeDialogTextSelectable(self, dlg):
        messageArea = dlg.get_message_area()
        for child in messageArea.get_children():
            if hasattr(child, "set_selectable"):
                child.set_selectable(True)
                child.set_can_focus(True)

    def runFilterProcess(self, command, description):
        process = subprocess.Popen(
            command, 0, None, None, subprocess.PIPE, subprocess.PIPE)
        out, err = process.communicate()
        if process.returncode != 0:
            errorText = err.decode("utf-8", errors="replace").strip()
            outputText = out.decode("utf-8", errors="replace").strip()
            if errorText and outputText:
                errorText = outputText + "\n" + errorText
            elif outputText:
                errorText = outputText
            message = "{} failed with exit code {}".format(
                description, process.returncode)
            if errorText:
                message += ": " + errorText
            self.showWarning(message)
            return False
        print(("output from {}: {}".format(description, out)))
        return True

    def confirmAverageAction(self, message, secondaryText, acceptLabel):
        dlg = Gtk.MessageDialog(self.dlg, Gtk.DialogFlags.MODAL,
                                Gtk.MessageType.WARNING,
                                Gtk.ButtonsType.NONE, message)
        dlg.format_secondary_text(secondaryText)
        dlg.add_button(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL)
        dlg.add_button(acceptLabel, Gtk.ResponseType.OK)
        response = dlg.run()
        dlg.destroy()
        return response == Gtk.ResponseType.OK

    def getFilterResultsDir(self):
        cachedir = RB.user_cache_dir() + "/DRC"
        filterResultsDir = cachedir + "/DRCFilters"
        if not os.path.exists(filterResultsDir):
            print(
                ("DRC cache dir does not exist : creating -> " +
                filterResultsDir))
            os.makedirs(filterResultsDir)
        return filterResultsDir

    def getSampleShift(self, distanceInCentimeter):
        sampleShift = 1.2849 * distanceInCentimeter
        if sampleShift >= 0:
            return int(sampleShift + 0.5)
        return int(sampleShift - 0.5)

    def loadAverageInputParams(self, files):
        if len(files) == 0:
            raise RuntimeError("no impulse response files selected")

        params = []
        for fileInfo in files:
            try:
                params.append(DRCFileTool.LoadWaveFile(fileInfo.fileName))
            except (OSError, RuntimeError, ValueError) as error:
                raise RuntimeError(
                    "could not read impulse response '%s': %s" %
                    (fileInfo.fileName, error))

        firstParams = params[0]
        numChannels = firstParams.numChannels
        sampleRate = firstParams.sampleRate
        if numChannels == 0:
            raise RuntimeError("impulse response file has no channels")

        for fileIndex, fileParams in enumerate(params):
            if fileParams.numChannels != numChannels:
                raise RuntimeError(
                    "all impulse response files must have the same number "
                    "of channels")
            if fileParams.sampleRate != sampleRate:
                raise RuntimeError(
                    "all impulse response files must have the same "
                    "sample rate")
            for channel in range(numChannels):
                if len(fileParams.data[channel]) == 0:
                    raise RuntimeError(
                        "impulse response file %d has no samples in channel "
                        "%d" % (fileIndex + 1, channel))
        return params

    def getAverageWeights(self, files):
        weights = []
        for fileInfo in files:
            weight = float(fileInfo.weightingFactor)
            if not math.isfinite(weight) or weight < 0:
                raise RuntimeError(
                    "weight factors must be finite and non-negative")
            weights.append(weight)

        weightSum = sum(weights)
        if math.isclose(weightSum, 1.0, rel_tol=0.0, abs_tol=1e-6):
            return weights
        if weightSum <= 0:
            raise RuntimeError(
                "weight factors sum to %.6f; they must sum to 1.0" %
                weightSum)

        message = "Weight factors sum to %.6f instead of 1.0." % weightSum
        secondaryText = (
            "Normalize every weight by dividing it by %.6f? This changes "
            "the averaging factors so that their sum is exactly 1.0." %
            weightSum)
        if not self.confirmAverageAction(
                message, secondaryText, "Normalize weights"):
            return None
        return [weight / weightSum for weight in weights]

    def getAverageImpulseLength(self, params):
        responseLengths = sorted(set(
            len(fileParams.data[channel])
            for fileParams in params
            for channel in range(fileParams.numChannels)))
        avgImpulseLength = responseLengths[-1]
        if len(responseLengths) == 1:
            return avgImpulseLength

        message = (
            "Impulse responses have different lengths: %s samples." %
            ", ".join(str(length) for length in responseLengths))
        secondaryText = (
            "Continue by zero-padding shorter responses to %d samples "
            "at the end? This assumes that missing trailing samples "
            "are silence." % avgImpulseLength)
        if not self.confirmAverageAction(
                message, secondaryText, "Pad shorter responses"):
            return None
        return avgImpulseLength

    def getAlignmentOrigins(self, files, params):
        numChannels = params[0].numChannels
        origins = []
        for channel in range(numChannels):
            alignedPeaks = [
                fileParams.absolutePeakPos[channel] +
                self.getSampleShift(fileInfo.centerDistanceInCentimeter)
                for fileInfo, fileParams in zip(files, params)
            ]
            origins.append(int(median(alignedPeaks) + 0.5))
        return origins

    def calculateAvgImpResponse(self, files, params, avgImpulseLength,
                                weights):
        projectDir = os.path.dirname(os.path.abspath(files[0].fileName))
        impOutputFile = projectDir + "/impOutputFile"\
                + datetime.datetime.now().strftime("%Y%m%d%H%M%S_") + "avg.wav"
        firstFileParam = params[0]
        numChannels = firstFileParam.numChannels
        alignmentOrigins = self.getAlignmentOrigins(files, params)
        #loop over all impulse responses for all chanels and
        #calculate average response
        result = DRCFileTool.WaveParams(numChannels)
        result.sampleRate = firstFileParam.sampleRate
        avgData = []
        for fileIndex, currFileInfo in enumerate(files):
            fileParams = params[fileIndex]
            for chanel in range(0, fileParams.numChannels):
                if len(avgData) <= chanel:
                    arr = [float(0.0)] * avgImpulseLength
                    avgData.append(arr)
                sourceStart = fileParams.absolutePeakPos[chanel] + \
                        self.getSampleShift(
                            currFileInfo.centerDistanceInCentimeter) - \
                        alignmentOrigins[chanel]
                print(("sourceStart:", sourceStart))
                outputStart = max(0, -sourceStart)
                outputEnd = min(
                    avgImpulseLength,
                    len(fileParams.data[chanel]) - sourceStart)
                for outputIndex in range(outputStart, outputEnd):
                    sourceIndex = sourceStart + outputIndex
                    avgValue = float(fileParams.data[chanel][sourceIndex] *
                            weights[fileIndex])
                    avgData[chanel][outputIndex] += avgValue
                    #print(("avgData[chanel][index] : ",
                    #    avgData[chanel][outputIndex],
                    #    params.data[chanel][sourceIndex]))
        #write the avg result to the result
        result.data = avgData
        print(("numChans Avg :", firstFileParam.numChannels,
            result.numChannels,
            impOutputFile))
        DRCFileTool.WriteWaveFile(result, impOutputFile)
        return impOutputFile

    def on_calculateDRC(self, param):
        drcMethod = self.comboDRC.get_active_text()
        self.warnIfMicCalibrationMissing(drcMethod)
        drcScript = [DependsWrapperImpl.find_plugin_file(self.parent, "calcFilterDRC")]
        pluginPath = os.path.dirname(os.path.abspath(drcScript[0]))
        filterResultFile = self.getFilterResultsDir() + "/Filter" + str(
            drcMethod) + datetime.datetime.now().strftime(
            "%Y%m%d%H%M%S") + ".wav"
        try:
            impRespFiles = self.impRespDlg.getImpRespFiles()
            params = self.loadAverageInputParams(impRespFiles)
            weights = self.getAverageWeights(impRespFiles)
        except (RuntimeError, ValueError, TypeError) as error:
            self.showWarning(str(error))
            return
        if weights is None:
            return

        avgImpulseLength = self.getAverageImpulseLength(params)
        if avgImpulseLength is None:
            return

        numChannels = params[0].numChannels
        #go through all impRespFiles, average them and pass the
        #result to the impRespFile
        avgImpRespFile = self.calculateAvgImpResponse(
            impRespFiles, params, avgImpulseLength, weights)
        soxMergeCall = ["sox", "-M"]
        channelFilterFile = ""
        for currChannel in range(0, numChannels):
            channelFilterFile = "/tmp/filter" + str(currChannel) + ".wav"
            soxMergeCall.append(channelFilterFile)
            #get target curve filename per channel
            targetCurveFileName = self.targetCurveDlg.getTargetCurveFileName(
                currChannel)
            if avgImpRespFile is None:
                self.showMsgBox("no file loaded")
                return
            if drcMethod == "DRC":
                drcScript = self.prepareDRC(avgImpRespFile, channelFilterFile,
                    targetCurveFileName)
                drcScript.append(avgImpRespFile)
                drcScript.append(channelFilterFile)
                drcScript.append(str(currChannel))
            elif drcMethod == "PORC":
                drcScript = [DependsWrapperImpl.find_plugin_file(self.parent, "calcFilterPORC")]
                porcCommand = pluginPath + "/porc/porc.py"
                if not os.path.isfile(porcCommand):
                    self.showMsgBox(
                        "porc.py not found. Please download from github and "
                        "install in the DRC plugin subfolder 'porc'")
                    return
                drcScript.append(porcCommand)
                drcScript.append(avgImpRespFile)
                drcScript.append(channelFilterFile)
                drcScript.append(str(currChannel))
                drcScript.append(targetCurveFileName)
                if self.porcCfgDlg.getMixedPhaseEnabled():
                    drcScript.append("--mixed")
            print(("drc command line: " + str(drcScript)))
            if not self.runFilterProcess(
                    drcScript, "filter calculation"):
                return
        #use sox to merge all results to one filter file
        soxMergeCall.append(filterResultFile)
        if not self.runFilterProcess(soxMergeCall, "Sox filter merge"):
            return
        self.filechooserbtn.set_filename(filterResultFile)
        self.set_filter()
        self.notebook.next_page()

    def warnIfMicCalibrationMissing(self, drcMethod):
        if drcMethod != "DRC":
            return
        if self.drcCfgDlg.getMicCalibrationFile():
            return
        self.showWarning(
            "Microphone calibration is highly recommended but optional. "
            "No microphone calibration file is specified; correction "
            "calculation will continue without one.")

    def on_close(self, shell):
        print("closing ui")
        self.inputVolumeUpdate.stop()
        self.dlg.set_visible(False)
        return True

    def show_ui(self, shell, state, dummy):
        print("showing UI")
        self.initUI()
        self.startInputVolumeUpdate()
        if shell is None:
            self.dlg.run()
            self.inputVolumeUpdate.stop()
        else:
            self.dlg.show_all()
            self.dlg.present()
        print("done showing UI")

    def on_destroy(self, widget, data):
        self.on_close(None)
        return True

    def on_Cancel(self, some_param):
        self.dlg.set_visible(False)
        self.inputVolumeUpdate.stop()
