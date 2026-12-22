import os
import struct
import subprocess
import tempfile
import unittest

import DRCFileTool


class MeasureChannelTests(unittest.TestCase):
    def setUp(self):
        self.tempDir = tempfile.TemporaryDirectory()
        self.binDir = os.path.join(self.tempDir.name, "bin")
        self.logDir = os.path.join(self.tempDir.name, "logs")
        os.mkdir(self.binDir)
        os.mkdir(self.logDir)
        self.writeStub("glsweep", """#!/bin/bash
previous=""
for argument in "$@"; do
    if [ -n "$previous" ]; then
        second_last="$previous"
    fi
    previous="$argument"
done
touch "$second_last" "$previous"
""")
        self.writeStub("sox", """#!/bin/bash
printf '%s\n' "$*" >> "$LOG_DIR/sox.args"
output=""
for argument in "$@"; do
    if [ "$argument" = "remix" ]; then
        break
    fi
    output="$argument"
done
touch "$output"
""")
        self.writeStub("arecord", """#!/bin/bash
for argument in "$@"; do
    output="$argument"
done
touch "$output"
""")
        self.writeStub("lsconv", """#!/bin/bash
for argument in "$@"; do
    output="$argument"
done
touch "$output"
""")
        self.writeStub("aplay", """#!/bin/bash
exit 0
""")
        self.writeStub("sync", """#!/bin/bash
exit 0
""")
        self.writeStub("sleep", """#!/bin/bash
exit 0
""")

    def tearDown(self):
        self.tempDir.cleanup()

    def writeStub(self, name, contents):
        path = os.path.join(self.binDir, name)
        with open(path, "w") as stub:
            stub.write(contents)
        os.chmod(path, 0o755)

    def test_selected_recording_channel_is_used_for_remix(self):
        environment = os.environ.copy()
        environment.update({
            "PATH": self.binDir + os.pathsep + environment["PATH"],
            "LOG_DIR": self.logDir,
        })
        measurePath = os.path.join(
            os.path.dirname(os.path.dirname(__file__)), "measure")
        outputPath = os.path.join(self.tempDir.name, "impulse.wav")
        result = subprocess.run([
            "bash", measurePath, "32", "44100", "5", "21000", "1", "2",
            "hw:1,0", "hw:0,0", outputPath, "0.5", "2", "2", "0",
        ], env=environment, capture_output=True, text=True)

        self.assertEqual(result.returncode, 0, result.stderr)
        with open(os.path.join(self.logDir, "sox.args")) as log:
            soxCalls = log.read().splitlines()
        recordConversions = [
            call for call in soxCalls
            if "msrecsweep0.wav" in call and "remix" in call
        ]
        self.assertEqual(len(recordConversions), 1)
        self.assertIn("remix 2 0", recordConversions[0])

    def test_raw_interleaved_samples_preserve_channel_order(self):
        rawPath = os.path.join(self.tempDir.name, "interleaved.raw")
        with open(rawPath, "wb") as rawFile:
            for sample in (1.0, 2.0, 3.0, 4.0):
                rawFile.write(struct.pack("f", sample))

        params = DRCFileTool.WaveParams(2)
        params.dataByteSize = 16
        params.sampleByteSize = 4
        loaded = DRCFileTool.LoadRawFile(rawPath, params)

        self.assertEqual(loaded.data, [[1.0, 3.0], [2.0, 4.0]])


if __name__ == "__main__":
    unittest.main()
