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

    def __init__(self, confirm=True):
        self.confirm = confirm
        self.prompts = []

    def getSampleShift(self, distance):
        return DRCUi.DRCDlg.getSampleShift(self, distance)

    def confirmAverageAction(self, message, secondary, acceptLabel):
        self.prompts.append((message, secondary, acceptLabel))
        return self.confirm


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


class AveragingTests(unittest.TestCase):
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
