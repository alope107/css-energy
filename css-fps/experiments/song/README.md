# Points in a song: cues.py

To time the show to its music (`timeline.json` `song.cues`, `../../music/README.md`). Not part of the build.

## Setup (once, ~3 GB with torch)

```sh
python3 -m venv --without-pip ~/venvs/song && curl -sS https://bootstrap.pypa.io/get-pip.py | ~/venvs/song/bin/python
~/venvs/song/bin/pip install librosa matplotlib imageio-ffmpeg
~/venvs/song/bin/pip install --index-url https://download.pytorch.org/whl/cpu torch torchaudio && ~/venvs/song/bin/pip install demucs
```

(The image has no `python3-venv`, hence `--without-pip` and get-pip. imageio-ffmpeg brings an ffmpeg binary; demucs
downloads its model, ~80 MB, on the first run.)

## Use

```sh
~/venvs/song/bin/python cues.py ../../music/miami-nights.opus --until 70 --out /tmp/cues
```

~1 min for 70 s (demucs on the CPU, cached in `--out` for the next run). It prints the beat grid, each stem's
entries and jumps, the drums stem's noise swells and pitched percussive voices, each with its beat, and writes
`--out/cues.png`: the stems' spectrograms with `timeline.json`'s cues and the bars drawn on them. What it lists are
candidates: which one is "the sax" is your call, by ear or from the instrument list (incompetech's
`https://incompetech.com/music/royalty-free/pieces.json` has one per track).

## What worked, what didn't

- **Source separation first.** On the mix an entry hides under what's already playing; in its stem it's a jump from
  silence. demucs `htdemucs_6s` put the tenor sax and the trumpets in "other", the strings in "vocals", the woodblocks
  and the swoosh in "drums".
- **Pitched percussion by band.** Two woodblocks differ by pitch: the percussive part (harmonic/percussive split) in
  third-octave bands, a hit counted against its band's own last second (the quiet hits before the kit comes in) and
  the bands either side (pitched, not broadband). A long FFT window (4096) smears the attacks; 1024 doesn't.
- **A constant-Q spectrogram** (a row per semitone) tells a moving line (a lead) from a held chord (a pad) by eye.
- **An AudioSet tagger** (PANNs, `Cnn14_DecisionLevelMax`, frame-wise "Saxophone", "Wood block", "Whoosh"...) was
  little help on synthwave: below 0.3 on the mix, and on the stems its "brass" and "sax" bumps came at the right
  sections but too weak to trust alone.
- **The beat grid**: librosa's beat tracker on the drums stem, then a line through the beats: the tempo to 0.1 BPM
  and the phase, so the platforms' stagger (two beats) lands on the beat.
