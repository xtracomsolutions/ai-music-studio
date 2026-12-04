"""The AI transcription pipeline.

Each stage is a separate module with plain inputs and outputs (numpy arrays and dataclasses),
so it can be tested on its own. `runner.py` chains the stages for a job, reports progress and
logs, and saves the results. Nothing here is simulated: every value comes from the audio.

Stages (in order):
    decode      validate, decode with FFmpeg, loudness-normalise (EBU R128)
    rhythm      tempo, beats, time signature, downbeats (librosa)
    spectral    harmonic/percussive separation and spectral features (librosa)
    tonality    musical key (Krumhansl-Kessler profiles on chroma + note histogram)
    notes       polyphonic note transcription (Basic Pitch, ONNX), melody/bass/harmony split
    chords      chord recognition on beat-synchronous chroma (templates + Viterbi smoothing)
    quantize    seconds -> beats on the detected beat grid, snapped to a 1/16 grid
    midi        Standard MIDI File (pretty_midi)
    notation    MusicXML score (music21)
    confidence  per-stage and overall confidence
"""
