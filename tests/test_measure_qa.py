import importlib.util
import os
import sys
import types
import unittest
from unittest import mock


def load_measure_qa():
    giModule = types.ModuleType("gi")
    repositoryModule = types.ModuleType("gi.repository")
    repositoryModule.RB = object()
    repositoryModule.Gtk = object()
    giModule.repository = repositoryModule

    dependsModule = types.ModuleType("DependsWrapper")
    dependsModule.DependsWrapperImpl = object

    modulePath = os.path.join(
        os.path.dirname(os.path.dirname(__file__)), "MeasureQADlg.py")
    spec = importlib.util.spec_from_file_location(
        "MeasureQADlgUnderTest", modulePath)
    module = importlib.util.module_from_spec(spec)
    moduleStubs = {
        "gi": giModule,
        "gi.repository": repositoryModule,
        "DependsWrapper": dependsModule,
    }
    with mock.patch.dict(sys.modules, moduleStubs):
        spec.loader.exec_module(module)
    return module


MeasureQA = load_measure_qa()


class MeasureQATests(unittest.TestCase):
    class FakeLabel:
        def __init__(self):
            self.text = None
            self.markup = None

        def set_text(self, text):
            self.text = text

        def set_markup(self, markup):
            self.markup = markup

    class FakeBuilder:
        def __init__(self, labels):
            self.labels = labels

        def get_object(self, objectId):
            return self.labels[objectId]

    def test_peak_to_peak_at_threshold_is_good(self):
        self.assertTrue(
            MeasureQA.MeasureQADlg.isRecordedSweepGood(-0.05, 0.05))

    def test_low_peak_to_peak_is_bad(self):
        self.assertFalse(
            MeasureQA.MeasureQADlg.isRecordedSweepGood(-0.04, 0.05))

    def test_invalid_reversed_range_is_bad(self):
        self.assertFalse(
            MeasureQA.MeasureQADlg.isRecordedSweepGood(0.5, -0.5))

    def test_bad_recording_sets_red_status(self):
        labels = {
            "labelInputSweepData": self.FakeLabel(),
            "labelRecordedSweepData": self.FakeLabel(),
            "labelImpResponseData": self.FakeLabel(),
            "labelRecomendationResult": self.FakeLabel(),
            "labelMeasQAStatus": self.FakeLabel(),
        }
        dialog = MeasureQA.MeasureQADlg.__new__(MeasureQA.MeasureQADlg)
        dialog.uibuilder = self.FakeBuilder(labels)
        dialog.genSweepFile = "generated.pcm"
        dialog.measSweepFile = "recorded.pcm"
        dialog.impRespFile = "impulse.pcm"
        audioParams = [
            types.SimpleNamespace(
                minSampleValue=[-0.5],
                minSampleValuePos=[1],
                maxSampleValue=[0.5],
                maxSampleValuePos=[2]),
            types.SimpleNamespace(
                minSampleValue=[-0.04],
                minSampleValuePos=[1],
                maxSampleValue=[0.05],
                maxSampleValuePos=[2]),
            types.SimpleNamespace(
                minSampleValue=[-0.5],
                minSampleValuePos=[1],
                maxSampleValue=[0.5],
                maxSampleValuePos=[2]),
        ]

        with mock.patch.object(
                MeasureQA.DRCFileTool, "LoadAudioFile",
                side_effect=audioParams):
            dialog.evalData()

        self.assertIn(
            '#cc0000', labels["labelMeasQAStatus"].markup)
        self.assertIn(
            'Bad quality', labels["labelMeasQAStatus"].markup)


if __name__ == "__main__":
    unittest.main()
