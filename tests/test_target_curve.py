import importlib.util
import math
import os
import sys
import types
import unittest
from unittest import mock


def load_target_curve_ui():
    giModule = types.ModuleType("gi")
    repositoryModule = types.ModuleType("gi.repository")
    repositoryModule.Gtk = types.SimpleNamespace(
        DrawingArea=object,
        VBox=object,
        Dialog=object,
        Tooltip=object,
    )
    repositoryModule.RB = object()
    giModule.repository = repositoryModule

    dependsModule = types.ModuleType("DependsWrapper")
    dependsModule.DependsWrapperImpl = object

    modulePath = os.path.join(
        os.path.dirname(os.path.dirname(__file__)), "DRCTargetCurveUI.py")
    spec = importlib.util.spec_from_file_location(
        "DRCTargetCurveUIUnderTest", modulePath)
    module = importlib.util.module_from_spec(spec)
    moduleStubs = {
        "gi": giModule,
        "gi.repository": repositoryModule,
        "DependsWrapper": dependsModule,
    }
    with mock.patch.dict(sys.modules, moduleStubs):
        spec.loader.exec_module(module)
    return module


TargetCurveUI = load_target_curve_ui()


class FakeChannelSelector:
    def __init__(self, activeId):
        self.activeId = activeId

    def get_active_id(self):
        return self.activeId


class FakePlot:
    def __init__(self):
        self.responses = None
        self.correctedResponses = None
        self.targetCurveLevel = None

    def setMeasuredResponses(self, responses):
        self.responses = responses

    def setCorrectedResponses(self, responses):
        self.correctedResponses = responses

    def setTargetCurveLevel(self, level):
        self.targetCurveLevel = level


class FakeContext:
    def __init__(self):
        self.moves = []
        self.lines = []

    def set_line_width(self, width):
        pass

    def set_source_rgb(self, red, green, blue):
        pass

    def move_to(self, x, y):
        self.moves.append((x, y))

    def line_to(self, x, y):
        self.lines.append((x, y))

    def stroke(self):
        pass


class FakeParams:
    numChannels = 2


class TargetCurveTests(unittest.TestCase):
    def test_smoothing_uses_selected_octave_width(self):
        response = [
            (100.0, 0.0),
            (110.0, 10.0),
            (120.0, 20.0),
            (130.0, 30.0),
            (140.0, 40.0),
            (150.0, 50.0),
        ]

        smoothed = TargetCurveUI.smoothFrequencyResponse(response, 1)

        self.assertEqual(smoothed[0][1], 20.0)
        self.assertEqual(smoothed[3][1], 25.0)
        self.assertEqual(smoothed[4][1], 25.0)
        self.assertEqual(smoothed[-1][1], 30.0)

    def test_no_smoothing_preserves_response(self):
        response = [(100.0, 0.0), (200.0, 10.0)]
        self.assertEqual(
            TargetCurveUI.smoothFrequencyResponse(response, 0), response)

    def test_flat_target_curve_draws_from_plot_edge(self):
        plot = object.__new__(TargetCurveUI.FrequencyResponsePlot)
        plot.targetCurve = [(0.0, 0.0), (22050.0, 0.0)]
        plot.targetCurveLevelOffset = 0.0
        plot.maxAmplitude = 20.0
        plot.maxFrequency = 22050.0
        context = FakeContext()

        plot.drawTargetCurve(context, 55, 25, 525, 235)

        self.assertEqual(len(context.moves), 1)
        self.assertEqual(len(context.lines), 1)
        self.assertEqual(context.moves[0][0], 55)
        self.assertGreater(context.lines[0][0], context.moves[0][0])

    def test_corrected_response_uses_distinct_color_and_dash(self):
        plot = object.__new__(TargetCurveUI.FrequencyResponsePlot)
        plot.measuredResponses = [(0, [(100.0, 0.0)])]
        plot.correctedResponses = [(0, [(100.0, 0.0)])]
        plot.targetCurve = []
        plot.maxFrequency = 22050.0
        plot.drawGrid = mock.Mock()
        plot.drawTargetCurve = mock.Mock()
        plot.drawResponse = mock.Mock()
        widget = mock.Mock()
        widget.get_allocated_width.return_value = 600
        widget.get_allocated_height.return_value = 300

        plot.on_draw(widget, mock.Mock())

        measuredCall, correctedCall = plot.drawResponse.call_args_list
        self.assertEqual(
            measuredCall.args[6:9], TargetCurveUI.CHANNEL_COLORS[0])
        self.assertEqual(
            correctedCall.args[6:9],
            TargetCurveUI.CORRECTED_CHANNEL_COLORS[0])
        self.assertTrue(correctedCall.kwargs["dashed"])

    def test_target_curve_level_aligns_to_response_peak(self):
        plot = object.__new__(TargetCurveUI.FrequencyResponsePlot)
        plot.targetCurve = [(0.0, 0.0), (22050.0, 0.0)]
        plot.targetCurveLevelOffset = 0.0
        plot.queue_draw = mock.Mock()

        plot.setTargetCurveLevel(-12.0)

        self.assertEqual(plot.targetCurveLevelOffset, -12.0)

    def test_measured_response_sets_amplitude_headroom(self):
        plot = object.__new__(TargetCurveUI.FrequencyResponsePlot)
        plot.queue_draw = mock.Mock()

        plot.setMeasuredResponses([(0, [(100.0, -15.0)])])

        self.assertEqual(plot.maxAmplitude, -10.0)
        self.assertAlmostEqual(
            plot.amplitudeToY(-10.0, 25.0, 235.0), 25.0)
        self.assertAlmostEqual(
            plot.amplitudeToY(-70.0, 25.0, 235.0), 260.0)

    def test_no_measured_response_uses_previous_amplitude_range(self):
        plot = object.__new__(TargetCurveUI.FrequencyResponsePlot)
        plot.queue_draw = mock.Mock()

        plot.setMeasuredResponses([])

        self.assertEqual(plot.maxAmplitude, 20.0)

    def test_smoothing_defaults_to_one_twelfth_octave(self):
        state = types.SimpleNamespace(
            smoothingSelector=mock.Mock(),
            on_smoothing_selection_changed=mock.Mock(),
        )

        TargetCurveUI.EQControl.populate_smoothing_selector(state)

        state.smoothingSelector.set_active_id.assert_called_once_with("12")

    def test_convolution_calculates_expected_samples(self):
        self.assertEqual(
            TargetCurveUI.convolve([1.0, 2.0, 3.0], [4.0, 5.0]),
            [4.0, 13.0, 22.0, 15.0])

    def test_raw_frequency_response_preserves_absolute_level(self):
        response = TargetCurveUI.calculateRawFrequencyResponse(
            [1.0, 2.0], 100)

        self.assertAlmostEqual(response[0][1], 20.0 * math.log10(3.0))

    def test_response_level_uses_highest_audible_value(self):
        level = TargetCurveUI.estimateResponseLevel([
            [(10.0, 100.0), (100.0, -10.0), (200.0, -5.0)],
            [(100.0, -7.0), (30000.0, 100.0)],
        ])

        self.assertEqual(level, -5.0)

    def test_average_response_level_ignores_low_and_high_cutoffs(self):
        level = TargetCurveUI.estimateAverageResponseLevel([
            [(20.0, -100.0), (100.0, -10.0), (10000.0, -20.0)],
            [(100.0, -20.0), (22050.0, -100.0)],
        ])

        self.assertEqual(level, -16.666666666666668)

    def test_convolution_pairs_channels_by_index(self):
        with mock.patch.object(
                TargetCurveUI, "convolve",
                side_effect=lambda impulse, filterKernel:
                    (impulse[0], filterKernel[0])) as convolveMock:
            with mock.patch.object(
                    TargetCurveUI, "calculateFrequencyResponse",
                    side_effect=lambda impulse, sampleRate: impulse):
                responses = TargetCurveUI.calculateConvolvedResponses(
                    [[1.0], [2.0]], [[10.0], [20.0]], 44100)

        self.assertEqual(responses, [(1.0, 10.0), (2.0, 20.0)])
        self.assertEqual(convolveMock.call_args_list, [
            mock.call([1.0], [10.0]),
            mock.call([2.0], [20.0]),
        ])

    def test_raw_convolution_pairs_channels_by_index(self):
        with mock.patch.object(
                TargetCurveUI, "convolve",
                side_effect=lambda impulse, filterKernel:
                    (impulse[0], filterKernel[0])) as convolveMock:
            with mock.patch.object(
                    TargetCurveUI, "calculateRawFrequencyResponse",
                    side_effect=lambda impulse, sampleRate: impulse):
                responses = TargetCurveUI.calculateConvolvedRawResponses(
                    [[1.0], [2.0]], [[10.0], [20.0]], 44100)

        self.assertEqual(responses, [(1.0, 10.0), (2.0, 20.0)])
        self.assertEqual(convolveMock.call_args_list, [
            mock.call([1.0], [10.0]),
            mock.call([2.0], [20.0]),
        ])

    def test_convolution_rejects_fewer_filter_channels(self):
        with self.assertRaisesRegex(RuntimeError, "fewer channels"):
            TargetCurveUI.calculateConvolvedResponses(
                [[1.0], [2.0]], [[10.0]], 44100)

    def test_all_channels_selection_updates_all_responses(self):
        state = types.SimpleNamespace(
            impRespParams=FakeParams(),
            channelSelector=FakeChannelSelector("all"),
            channelResponses=[[(100.0, 0.0)], [(100.0, 5.0)]],
            correctedChannelResponses=[[(100.0, 1.0)], [(100.0, 6.0)]],
            showCorrectedResponses=False,
            smoothingDivisions=0,
            plot=FakePlot(),
        )

        TargetCurveUI.EQControl.update_measured_responses(state)

        self.assertEqual(state.plot.responses, [
            (0, [(100.0, 0.0)]),
            (1, [(100.0, 5.0)]),
        ])
        self.assertEqual(state.plot.targetCurveLevel, 2.5)

    def test_specific_channel_selection_updates_only_that_response(self):
        state = types.SimpleNamespace(
            impRespParams=FakeParams(),
            channelSelector=FakeChannelSelector("1"),
            channelResponses=[[(100.0, 0.0)], [(100.0, 5.0)]],
            correctedChannelResponses=[[(100.0, 1.0)], [(100.0, 6.0)]],
            showCorrectedResponses=False,
            smoothingDivisions=0,
            plot=FakePlot(),
        )

        TargetCurveUI.EQControl.update_measured_responses(state)

        self.assertEqual(state.plot.responses, [(1, [(100.0, 5.0)])])
        self.assertEqual(state.plot.targetCurveLevel, 5.0)

    def test_corrected_responses_use_selected_smoothing(self):
        state = types.SimpleNamespace(
            impRespParams=FakeParams(),
            channelSelector=FakeChannelSelector("all"),
            channelResponses=[
                [(100.0, 0.0), (110.0, 10.0)],
                [(100.0, 5.0), (110.0, 15.0)],
            ],
            correctedChannelResponses=[
                [(100.0, 0.0), (110.0, 10.0)],
                [(100.0, 5.0), (110.0, 15.0)],
            ],
            showCorrectedResponses=True,
            smoothingDivisions=1,
            plot=FakePlot(),
        )

        TargetCurveUI.EQControl.update_measured_responses(state)

        self.assertEqual(state.plot.correctedResponses, [
            (0, [(100.0, 5.0), (110.0, 5.0)]),
            (1, [(100.0, 10.0), (110.0, 10.0)]),
        ])
        self.assertEqual(state.plot.targetCurveLevel, 15.0)


if __name__ == "__main__":
    unittest.main()
