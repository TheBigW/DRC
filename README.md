# DRC

A Rhythmbox plugin for digital room correction.

DRC measures the response of a loudspeaker/room system, calculates a correction
filter, and applies that filter to audio played by Rhythmbox. The plugin can
also use an existing impulse response or filter created by another tool.

The usual workflow has three independent stages:

1. Measure or load an impulse response.
2. Configure a target curve and calculate a filter.
3. Load the filter and apply it to playback.

The plugin supports DRC and PORC filter calculation, mono and multi-channel
measurements, multiple measurements averaged together, and a standalone
Python UI.

## Using the plugin

### 1. Measure or load an impulse response

Open the plugin's **Measure** page and select the playback device, recording
device, input channel, sample rate, and sweep duration. The sweep level can be
adjusted with the amplitude slider.

The measurement process:

- Plays a logarithmic sine sweep.
- Records the response.
- Calculates an impulse response.
- Opens a measurement-quality dialog.

The quality dialog shows the generated sweep, recorded sweep, and impulse
response sample ranges. It warns when the recorded peak-to-peak level is too
low. The recorded sweep can also be opened in Audacity for a visual check.

The quality dialog has three outcomes:

- **Reject**: discard the measurement and repeat it.
- **Proceed**: keep the measurement and continue with another one.
- **Done**: keep the measurement and finish the measurement sequence.

This supports iterative measurement sessions as well as averaging several
accepted measurements.

Use **Load impulse response** when an impulse response already exists. Existing
files can be selected through the impulse-response dialog. Impulse responses
and filters from external tools can be used as long as they have compatible
WAV/IRS data and sample rates.

The **calculate filter** and **Target Curve Settings** buttons remain disabled
until at least one impulse response is loaded. Their tooltip explains this
requirement.

#### Separate channels

The measurement page can measure separate channels and specify the number of
channels. This is useful for stereo and multi-channel systems. A separate
impulse response is produced for each channel.

#### Averaging multiple measurements

The impulse-response dialog accepts multiple files. Each file has a weighting
factor and optional center-distance value. The plugin aligns the impulse
responses, applies the configured weights, and creates an averaged impulse
response for filter calculation.

A useful measurement set is one central listening-position measurement plus
several measurements near that position. The central measurement normally
receives the largest weight. The averaging dialog shows the alignment and
weighting information before it creates the averaged file.

### 2. Configure the target curve

Select **Target Curve Settings** after loading an impulse response.

The target curve editor provides:

- Channel selection: one channel or all channels.
- Smoothing: no smoothing, 1/12, 1/6, 1/3, 1/2, or 1 octave.
- Add/remove target curve bands.
- A measured-response plot.
- A save button for the target curve file.

The target curve is an offset in dB relative to the measured response. It is
not an absolute output level. The editor therefore estimates a useful visual
level:

- Without test convolution, it uses the average measured level from 100 Hz to
  10 kHz, avoiding the steep low/high cutoff regions.
- With test convolution, it uses the highest audible level of the convolved
  response.

The vertical plot range is adaptive. Its maximum is the measured-response peak
plus 5 dB of headroom, while keeping a 60 dB display range.

#### Test convolution

If a filter file is already selected, **Test convolution** convolves the loaded
impulse response with that filter and displays the result.

- The original measured response uses the normal channel colors.
- The test-convolution result uses darker channel colors and a dashed line.
- The target curve is aligned to the convolved result after test convolution.

Test convolution is a preview only. It does not replace or modify the selected
filter.

### 3. Calculate a filter

Select **calculate filter** after loading an impulse response. The plugin
supports:

- **DRC**: uses the `drc` command and the configured DRC settings.
- **PORC**: uses `porc.py` and its optional settings.

The DRC configuration dialog controls the DRC base configuration, microphone
calibration, and normalization method. The PORC configuration dialog controls
PORC-specific options, including mixed-phase operation.

The generated filter is written to the filter-results directory and selected in
the filter chooser. Filter calculation and filter-merging failures are shown
as warnings with the command's output.

### 4. Apply the filter

Use the filter chooser to load a WAV or IRS filter file. The plugin can apply
the filter in one of the available FIR modes:

- **GStreamer FIR**: applies the filter to Rhythmbox playback.
- **BruteFIR**: generates a BruteFIR configuration/filter split for system-wide
  use.
- **Disabled**: does not apply room correction.

The selected filter mode and filter file are saved in the plugin configuration.

## Home-cinema and multi-channel use

The plugin can measure and correct multiple channels, including 5.1 layouts.
The measurement path uses digital/multichannel output; analog multi-channel
interfaces are not fully supported.

For DRC filter creation, the LFE channel may require special treatment. The
BruteFIR setup can disable LFE correction when the generated result is not
usable.

## Standalone mode

The UI can be started without Rhythmbox:

```sh
python3 DRCStandalone.py
```

The standalone mode uses the same UI and filter workflow, but it does not
provide Rhythmbox playback integration.

## Installation

For a user-local Rhythmbox plugin:

```sh
mkdir -p ~/.local/share/rhythmbox/plugins
cp -a . ~/.local/share/rhythmbox/plugins/DRC
```

Alternatively, install system-wide with:

```sh
sudo make install
```

Then enable **DRC** in Rhythmbox's plugin settings.

## Dependencies

### General

- Python 3
- `python3-lxml`
- GTK 3 Python bindings (`gi`)
- Rhythmbox plugin support

### Measurement

- `sox`
- `alsa-utils` (`aplay` and `arecord`)
- A recording device that supports 32-bit float capture

On Ubuntu/Debian:

```sh
sudo apt-get install python3-lxml alsa-utils sox
```

Audacity is optional but useful for inspecting the recorded sweep.

### DRC filter creation

- `sox`
- The `drc` executable

```sh
sudo apt-get install sox drc
```

### PORC filter creation

- `sox`
- PORC and its Python dependencies

The plugin expects PORC at:

```text
porc/porc.py
```

PORC normally requires NumPy, SciPy, and Matplotlib.

## Measurement and room-acoustics notes

- A calibrated microphone is recommended for repeatable measurements.
- The microphone should point toward the speakers and be positioned at the
  normal listening position.
- Start with a low playback level and increase it only until the room and
  equipment are not being overdriven.
- A longer, louder measurement generally has a better signal-to-noise ratio,
  but excessive level can cause distortion or furniture vibration.
- A 20-second sweep is a useful starting point.
- Point the microphone toward the speakers, with the microphone capsule at the
  usual listening position.
- Room correction cannot separate direct sound from reflections. Acoustic
  treatment is still useful for early reflections and for improving stereo
  imaging.
- Bass below approximately 80 Hz is particularly difficult to correct with a
  filter. Speaker/subwoofer placement and multiple subwoofers can be more
  effective.

## Limitations and known issues

- DRC filter creation exposes only a subset of DRC's configuration options.
- Multi-channel correction requires compatible GStreamer FIR support. The
  repository includes patches for supported GStreamer versions.
- The LFE channel may not produce a good DRC correction. The BruteFIR setup can
  disable LFE correction when needed.
- Multi-channel analog-output measurement is not fully supported; the current
  measurement path focuses on digital/multichannel output.
- After applying a filter, some distributions may require restarting
  Rhythmbox.
- Continuous gapless playback may have small interruptions because the plugin
  resets the filter at track boundaries.
- BruteFIR setup may require additional manual ALSA-loop configuration.

## Raspberry Pi

Rhythmbox and room correction can run on Raspberry Pi. GStreamer FIR and
BruteFIR filtering are usable, although multi-channel USB sound cards can be
more difficult to configure. Measurement itself works on the Pi, but the
availability of ALSA devices and supported sample formats still depends on the
specific hardware.

## Target curve file format

Target curve files contain one frequency/amplitude pair per line:

```text
0.00 -100.00
100.00 -2.00
1000.00 0.00
22050.00 -100.00
```

The editor writes the target curve as a sorted list. The first point is normally
at 0 Hz and the final point at the Nyquist frequency, with extreme amplitudes
used as cutoff markers.

## Development and tests

Run the test suite with:

```sh
make test
```

The tests cover response calculation, smoothing, convolution, target-curve
level estimation, channel selection, averaging, measurement quality, and
measurement-dependent button state.
