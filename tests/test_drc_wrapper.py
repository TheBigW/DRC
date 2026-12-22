import os
import subprocess
import tempfile
import unittest


class DRCWrapperTests(unittest.TestCase):
    def setUp(self):
        self.tempDir = tempfile.TemporaryDirectory()
        self.binDir = os.path.join(self.tempDir.name, "bin")
        self.workDir = os.path.join(self.tempDir.name, "work")
        os.mkdir(self.binDir)
        os.mkdir(self.workDir)
        self.logDir = os.path.join(self.tempDir.name, "logs")
        os.mkdir(self.logDir)
        self.writeStub("soxi", """#!/bin/bash
printf '%s\\n' "$@" > "$LOG_DIR/soxi.args"
echo 'Sample Rate    : 48000'
""")
        self.writeStub("sox", """#!/bin/bash
printf '%s\\n' "$@" > "$LOG_DIR/sox.args"
for argument in "$@"; do
    if [ "$argument" = "remix" ]; then
        break
    fi
    last="$argument"
done
printf 'output' > "$last"
""")
        self.writeStub("drc", """#!/bin/bash
printf '%s\\n' "$@" > "$LOG_DIR/drc.args"
for argument in "$@"; do
    case "$argument" in
        --PSOutFile=*) printf 'filter' > "${argument#*=}" ;;
        --TCOutFile=*) printf 'target' > "${argument#*=}" ;;
    esac
done
exit "${DRC_STATUS:-0}"
""")

    def tearDown(self):
        self.tempDir.cleanup()

    def writeStub(self, name, contents):
        path = os.path.join(self.binDir, name)
        with open(path, "w") as stub:
            stub.write(contents)
        os.chmod(path, 0o755)

    def runWrapper(self, impulsePath, status=0):
        configPath = os.path.join(self.tempDir.name, "config with spaces.drc")
        with open(configPath, "w") as config:
            config.write("BCSampleRate = 44100\n")
        outputPath = os.path.join(self.tempDir.name, "filter with spaces.wav")
        environment = os.environ.copy()
        environment.update({
            "PATH": self.binDir + os.pathsep + environment["PATH"],
            "LOG_DIR": self.logDir,
            "TMP": self.workDir,
            "DRC_STATUS": str(status),
        })
        wrapperPath = os.path.join(
            os.path.dirname(os.path.dirname(__file__)), "calcFilterDRC")
        result = subprocess.run(
            [wrapperPath, configPath, impulsePath, outputPath, "1"],
            env=environment, capture_output=True, text=True)
        return result, outputPath

    def test_wav_arguments_are_quoted_and_sample_rate_is_overridden(self):
        impulsePath = os.path.join(
            self.tempDir.name, "impulse with spaces.wav")
        with open(impulsePath, "wb") as impulse:
            impulse.write(b"wav")

        result, outputPath = self.runWrapper(impulsePath)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(os.path.exists(outputPath))
        with open(os.path.join(self.logDir, "soxi.args")) as log:
            self.assertEqual(log.read().splitlines(), [impulsePath])
        with open(os.path.join(self.logDir, "drc.args")) as log:
            arguments = log.read().splitlines()
        self.assertIn("--BCSampleRate=48000", arguments)
        self.assertIn(
            os.path.join(self.tempDir.name, "config with spaces.drc"),
            arguments)

    def test_drc_failure_is_propagated(self):
        impulsePath = os.path.join(self.tempDir.name, "impulse.pcm")
        with open(impulsePath, "wb") as impulse:
            impulse.write(b"pcm")

        result, outputPath = self.runWrapper(impulsePath, status=7)

        self.assertEqual(result.returncode, 7)
        self.assertFalse(os.path.exists(outputPath))


if __name__ == "__main__":
    unittest.main()
