import importlib.util
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

import DRCFileTool


def load_drc_ui():
    giModule = types.ModuleType("gi")
    repositoryModule = types.ModuleType("gi.repository")
    repositoryModule.Gtk = object()
    repositoryModule.RB = object()
    giModule.repository = repositoryModule

    stubModules = {}
    for moduleName in (
            "DependsWrapper", "DRCConfig", "MeasureQADlg", "TargetCurveDlg",
            "ChannelSelDlg", "PORCCfgDlg", "DRCCfgDlg", "ImpRespDlg"):
        stubModules[moduleName] = types.ModuleType(moduleName)

    stubModules["DependsWrapper"].DependsWrapperImpl = object
    stubModules["DRCConfig"].DRCConfig = object
    stubModules["MeasureQADlg"].MeasureQADlg = object
    stubModules["MeasureQADlg"].MeasureQARetVal = object
    stubModules["TargetCurveDlg"].TargetCurveDlg = object
    stubModules["ChannelSelDlg"].ChanelSelDlg = object
    stubModules["PORCCfgDlg"].PORCCfgDlg = object
    stubModules["DRCCfgDlg"].DRCCfgDlg = object
    stubModules["ImpRespDlg"].ImpRespDlg = object

    alsaModule = types.ModuleType("alsaTools")
    alsaModule.InputVolumeProcess = object
    alsaModule.AlsaDevices = object
    alsaModule.AlsaDevice = object
    stubModules["alsaTools"] = alsaModule

    moduleStubs = {"gi": giModule, "gi.repository": repositoryModule}
    moduleStubs.update(stubModules)
    modulePath = os.path.join(
        os.path.dirname(os.path.dirname(__file__)), "DRCUi.py")
    spec = importlib.util.spec_from_file_location("DRCUiUnderTest", modulePath)
    module = importlib.util.module_from_spec(spec)
    with mock.patch.dict(sys.modules, moduleStubs):
        spec.loader.exec_module(module)
    return module


DRCUi = load_drc_ui()


class FileInfo:
    def __init__(self, weight=1.0, distance=0.0):
        self.fileName = "unused.wav"
        self.weightingFactor = weight
        self.centerDistanceInCentimeter = distance


class FakeDlg:
    getAlignmentOrigins = DRCUi.DRCDlg.getAlignmentOrigins
    makeDialogTextSelectable = DRCUi.DRCDlg.makeDialogTextSelectable

    def __init__(self, confirm=True):
        self.confirm = confirm
        self.prompts = []

    def getSampleShift(self, distance):
        return DRCUi.DRCDlg.getSampleShift(self, distance)

    def confirmAverageAction(self, message, secondary, acceptLabel):
        self.prompts.append((message, secondary, acceptLabel))
        return self.confirm

    def showWarning(self, message):
        self.prompts.append(message)


def makeResponse(peaks, length=30):
    params = DRCFileTool.WaveParams(len(peaks))
    params.sampleRate = 44100
    params.data = []
    params.absolutePeakPos = []
    for peak in peaks:
        data = [0.0] * length
        data[peak] = 1.0
        params.data.append(data)
        params.absolutePeakPos.append(peak)
    return params


class FakeButton:
    def __init__(self):
        self.sensitive = None
        self.tooltip = None

    def set_sensitive(self, sensitive):
        self.sensitive = sensitive

    def set_tooltip_text(self, tooltip):
        self.tooltip = tooltip


class AveragingTests(unittest.TestCase):
    def test_drc_calculation_warns_when_mic_calibration_is_missing(self):
        dlg = FakeDlg()
        dlg.drcCfgDlg = mock.Mock()
        dlg.drcCfgDlg.getMicCalibrationFile.return_value = None

        DRCUi.DRCDlg.warnIfMicCalibrationMissing(dlg, "DRC")

        self.assertEqual(len(dlg.prompts), 1)
        self.assertIn("highly recommended but optional", dlg.prompts[0])
        self.assertIn("without one", dlg.prompts[0])

    def test_drc_calculation_does_not_warn_with_mic_calibration(self):
        dlg = FakeDlg()
        dlg.drcCfgDlg = mock.Mock()
        dlg.drcCfgDlg.getMicCalibrationFile.return_value = "/tmp/mic.txt"

        DRCUi.DRCDlg.warnIfMicCalibrationMissing(dlg, "DRC")

        self.assertEqual(dlg.prompts, [])

    def test_porc_calculation_does_not_warn_about_mic_calibration(self):
        dlg = FakeDlg()
        dlg.drcCfgDlg = mock.Mock()

        DRCUi.DRCDlg.warnIfMicCalibrationMissing(dlg, "PORC")

        dlg.drcCfgDlg.getMicCalibrationFile.assert_not_called()
        self.assertEqual(dlg.prompts, [])

    def test_measurement_dependent_buttons_disabled_without_measurement(self):
        state = types.SimpleNamespace(
            impRespDlg=mock.Mock(),
            calculateFilterButton=FakeButton(),
            targetCurveButton=FakeButton(),
        )
        state.impRespDlg.getImpRespFiles.return_value = []

        DRCUi.DRCDlg.updateMeasurementDependentButtons(state)

        self.assertFalse(state.calculateFilterButton.sensitive)
        self.assertFalse(state.targetCurveButton.sensitive)
        self.assertEqual(
            state.calculateFilterButton.tooltip,
            "Load a measurement / impulse response first")
        self.assertEqual(
            state.targetCurveButton.tooltip,
            "Load a measurement / impulse response first")

    def test_measurement_dependent_buttons_enabled_with_measurement(self):
        state = types.SimpleNamespace(
            impRespDlg=mock.Mock(),
            calculateFilterButton=FakeButton(),
            targetCurveButton=FakeButton(),
        )
        state.impRespDlg.getImpRespFiles.return_value = [object()]

        DRCUi.DRCDlg.updateMeasurementDependentButtons(state)

        self.assertTrue(state.calculateFilterButton.sensitive)
        self.assertTrue(state.targetCurveButton.sensitive)
        self.assertIsNone(state.calculateFilterButton.tooltip)
        self.assertIsNone(state.targetCurveButton.tooltip)

    def test_warning_dialog_text_is_selectable(self):
        class FakeLabel:
            def __init__(self):
                self.selectable = False
                self.canFocus = False

            def set_selectable(self, value):
                self.selectable = value

            def set_can_focus(self, value):
                self.canFocus = value

        class FakeMessageArea:
            def __init__(self, label):
                self.label = label

            def get_children(self):
                return [self.label]

        class FakeDialog:
            def __init__(self, label):
                self.label = label
                self.messageArea = FakeMessageArea(label)

            def get_message_area(self):
                return self.messageArea

            def run(self):
                return None

            def destroy(self):
                return None

        label = FakeLabel()
        dialog = FakeDialog(label)
        dlg = FakeDlg()
        dlg.dlg = None
        gtk = types.SimpleNamespace(
            MessageDialog=mock.Mock(return_value=dialog),
            DialogFlags=types.SimpleNamespace(MODAL=1),
            MessageType=types.SimpleNamespace(WARNING=2),
            ButtonsType=types.SimpleNamespace(CLOSE=3),
        )
        with mock.patch.object(DRCUi, "Gtk", gtk):
            DRCUi.DRCDlg.showWarning(dlg, "copy this")

        self.assertTrue(label.selectable)
        self.assertTrue(label.canFocus)

    def test_filter_process_failure_is_reported(self):
        class FailedProcess:
            returncode = 7

            def communicate(self):
                return (b"converting to pcm", b"DRC failed")

        dlg = FakeDlg()
        with mock.patch.object(
                DRCUi.subprocess, "Popen", return_value=FailedProcess()):
            result = DRCUi.DRCDlg.runFilterProcess(
                dlg, ["drc"], "filter calculation")

        self.assertFalse(result)
        self.assertIn("exit code 7", dlg.prompts[-1])
        self.assertIn("converting to pcm", dlg.prompts[-1])
        self.assertIn("DRC failed", dlg.prompts[-1])

    def test_distance_rounding_is_symmetric(self):
        dlg = FakeDlg()
        self.assertEqual(DRCUi.DRCDlg.getSampleShift(dlg, 0.4), 1)
        self.assertEqual(DRCUi.DRCDlg.getSampleShift(dlg, -0.4), -1)
        self.assertEqual(DRCUi.DRCDlg.getSampleShift(dlg, 0.3), 0)
        self.assertEqual(DRCUi.DRCDlg.getSampleShift(dlg, -0.3), 0)

    def test_alignment_uses_channels_and_not_file_order_or_weight(self):
        params = [
            makeResponse([8, 18]),
            makeResponse([10, 20]),
            makeResponse([12, 22]),
        ]
        files = [
            FileInfo(weight=0.8),
            FileInfo(weight=0.1),
            FileInfo(weight=0.1),
        ]
        dlg = FakeDlg()
        origins = DRCUi.DRCDlg.getAlignmentOrigins(dlg, files, params)
        self.assertEqual(origins, [10, 20])

        reorderedFiles = [files[2], files[0], files[1]]
        reorderedParams = [params[2], params[0], params[1]]
        reorderedOrigins = DRCUi.DRCDlg.getAlignmentOrigins(
            dlg, reorderedFiles, reorderedParams)
        self.assertEqual(reorderedOrigins, origins)

    def test_negative_peaks_and_channel_offsets_are_aligned(self):
        params = [
            makeResponse([8, 18]),
            makeResponse([10, 20]),
            makeResponse([12, 22]),
        ]
        for response in params:
            response.data[0][response.absolutePeakPos[0]] = -1.0
        files = [
            FileInfo(weight=0.8),
            FileInfo(weight=0.1),
            FileInfo(weight=0.1),
        ]
        captured = {}

        def captureWrite(result, output):
            captured["data"] = result.data

        with mock.patch.object(DRCFileTool, "WriteWaveFile", captureWrite):
            DRCUi.DRCDlg.calculateAvgImpResponse(
                FakeDlg(), files, params, 30, [0.8, 0.1, 0.1])

        self.assertEqual(captured["data"][0][10], -1.0)
        self.assertEqual(captured["data"][1][20], 1.0)

    def test_length_mismatch_requires_confirmation(self):
        params = [makeResponse([9], length=10),
                  makeResponse([10], length=20)]
        dlg = FakeDlg(confirm=False)
        self.assertIsNone(DRCUi.DRCDlg.getAverageImpulseLength(dlg, params))
        self.assertEqual(dlg.prompts[-1][2], "Pad shorter responses")

        dlg.confirm = True
        self.assertEqual(DRCUi.DRCDlg.getAverageImpulseLength(dlg, params), 20)

    def test_weight_mismatch_requires_confirmation(self):
        files = [FileInfo(0.25), FileInfo(0.25)]
        dlg = FakeDlg(confirm=False)
        self.assertIsNone(DRCUi.DRCDlg.getAverageWeights(dlg, files))
        self.assertEqual(dlg.prompts[-1][2], "Normalize weights")

        dlg.confirm = True
        weights = DRCUi.DRCDlg.getAverageWeights(dlg, files)
        self.assertEqual(weights, [0.5, 0.5])

    def test_wav_conversion_failure_raises_runtime_error(self):
        params = DRCFileTool.WaveParams(1)
        params.data[0] = [0.0, 1.0]

        class FailedProcess:
            returncode = 1

            def communicate(self):
                return (b"", b"conversion failed")

        with mock.patch.object(
                DRCFileTool.subprocess, "Popen",
                return_value=FailedProcess()):
            with self.assertRaisesRegex(RuntimeError, "conversion failed"):
                DRCFileTool.WriteWaveFile(params, "/tmp/failed-average.wav")

    def test_missing_wav_output_raises_runtime_error(self):
        params = DRCFileTool.WaveParams(1)
        params.data[0] = [0.0, 1.0]

        class SuccessfulProcess:
            returncode = 0

            def communicate(self):
                return (b"", b"")

        with tempfile.TemporaryDirectory() as directory:
            output = os.path.join(directory, "missing.wav")
            with mock.patch.object(
                    DRCFileTool.subprocess, "Popen",
                    return_value=SuccessfulProcess()):
                with self.assertRaisesRegex(RuntimeError, "output file is missing"):
                    DRCFileTool.WriteWaveFile(params, output)


if __name__ == "__main__":
    unittest.main()
