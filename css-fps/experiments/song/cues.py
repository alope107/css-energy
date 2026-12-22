"""cues.py: points in a song, to time the show by (timeline.json song.cues). Not part of the build.

    python cues.py SONG [--until 70] [--out DIR] [--timeline ../../timeline.json]

Needs a venv (README.md): librosa, demucs (+ torch), imageio-ffmpeg, matplotlib. Prints, for the song's first --until s:

  beats     the beat grid (a line fitted through the drums' beats: period and phase), so a cue can be given as a beat
  stems     demucs (htdemucs_6s) splits the song into drums, bass, guitar, piano, vocals, other; for each, when it
            comes in and when it jumps (its level up 8 dB or more on the last 2 s): an instrument entering is a jump in
            one stem, which in the mix hides under the rest (a sax lands in "other", strings or a pad in "vocals",
            trumpets in "other" or "guitar": which stem is a guess, the times aren't)
  swells    a noise swell (a swoosh, a riser): the drums stem rising to a peak with a flat (noise-like) spectrum; its
            start (30 dB under the peak), peak and ring-out (20 dB under, after)
  voices    the drums stem's percussive hits (harmonic/percussive split) by pitch: each pitched voice (a woodblock,
            a clave, a cowbell) with its first hit and count, so "the second woodblock" is the second voice to start
  plot      DIR/cues.png: each stem's spectrogram, with timeline.json's cues and the bars drawn on it, to check them by eye

It finds candidates; naming them is by ear (or by the artist's instrument list: incompetech's pieces.json has one).
"""
import argparse, json, os, subprocess, sys
import numpy as np


def decode(song, wav, until):
    import imageio_ffmpeg
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-v', 'error', '-y', '-i', song, '-t', str(until), '-ar', '44100', '-ac', '2', wav], check=True)


def stems(wav, out):
    d = os.path.join(out, 'htdemucs_6s', os.path.splitext(os.path.basename(wav))[0])
    if not os.path.exists(os.path.join(d, 'drums.wav')):
        import imageio_ffmpeg
        env = dict(os.environ, PATH=os.path.dirname(imageio_ffmpeg.get_ffmpeg_exe()) + os.pathsep + os.environ['PATH'])
        subprocess.run([sys.executable, '-m', 'demucs', '-n', 'htdemucs_6s', '-o', out, wav], check=True, env=env)
    return {n: os.path.join(d, n + '.wav') for n in ('drums', 'bass', 'guitar', 'piano', 'vocals', 'other')}


def level(y, sr, hop):
    import librosa
    return librosa.amplitude_to_db(librosa.feature.rms(y=y, hop_length=hop, frame_length=4 * hop)[0] + 1e-6, ref=1.0)


def beats(drums, sr):
    import librosa
    on = librosa.onset.onset_strength(y=drums, sr=sr, hop_length=128)
    _, b = librosa.beat.beat_track(onset_envelope=on, sr=sr, hop_length=128, tightness=400)
    t = librosa.frames_to_time(b, sr=sr, hop_length=128)
    t = t[t > t[0] + 4] if len(t) > 16 else t       # (the first beats before the grid settles)
    k = np.round((t - t[0]) / np.median(np.diff(t)))
    period, phase = np.polyfit(k, t, 1)
    return period, phase % period


def entries(y, sr):
    """(time, kind, dB): the stem coming in (its level over the last 1 s above -40 dB, after a time under -50) and
    jumping (its mean level over 0.5 s 6 dB or more over its last 2 s)"""
    import scipy.ndimage as nd
    hop = 512
    L = level(y, sr, hop)
    S = nd.maximum_filter1d(L, int(sr / hop), origin=(int(sr / hop) - 1) // 2)     # (the loudest of the last 1 s: hits and their gaps one level)
    M = nd.uniform_filter1d(L, int(0.5 * sr / hop), origin=(int(0.5 * sr / hop) - 1) // 2)     # (the mean of the last 0.5 s)
    t = np.arange(len(L)) * hop / sr
    out, quiet, last, w = [], True, -9, int(2 * sr / hop)
    for i in range(len(L)):
        if quiet and S[i] > -40:
            out.append((t[i], 'comes in', S[i])); quiet = False; last = t[i]
        elif S[i] < -50:
            quiet = True
        elif i > 2 * w and not quiet:
            prev = np.median(M[i - 2 * w:i - w])
            if M[i] - prev > 6 and t[i] - last > 1.5 and M[i] > -35:
                # (the jump's start: where the level left the last 2 s's)
                j = i
                while j > i - w and M[j - 1] - prev > 2: j -= 1
                if t[j] - (out[-1][0] if out else -9) > 2:      # (not the same rise again, nor the stem coming in)
                    out.append((t[j], f'jumps +{M[i] - prev:.0f} dB', M[i]))
                last = t[i]
    return out


def swells(drums, sr):
    import librosa
    hop = 256
    L = level(drums, sr, hop)
    flat = librosa.feature.spectral_flatness(y=drums, hop_length=hop)[0][:len(L)]
    t = np.arange(len(L)) * hop / sr
    out, i = [], 0
    while i < len(L):
        j = min(len(L), i + int(4 * sr / hop))
        pk = i + int(np.argmax(L[i:j]))
        s = pk
        while s > 0 and L[s] > L[pk] - 30: s -= 1
        e = pk
        while e < len(L) - 1 and L[e] > L[pk] - 20: e += 1
        # a swell: a slow, steady rise (0.4-3 s to the peak, mostly up) of noise (flat), not a hit or a run of hits
        sm = np.convolve(L[s:pk + 1], np.ones(8) / 8, mode='valid')
        steady = len(sm) > 2 and np.mean(np.diff(sm) > 0) > 0.8
        if 0.4 < t[pk] - t[s] < 3 and steady and np.median(flat[s:pk + 1]) > 0.01 and L[pk] > -40:
            out.append((t[s], t[pk], t[e])); i = e + 1
        else:
            i = j
    return out


def voices(drums, sr):
    """pitched percussive voices (woodblocks, claves, cowbells) in the percussive part of the drums stem, by
    third-octave band: a hit is a peak of the band's level that is 4x its own last second's median (so the quiet hits
    before the kit comes in count as well as the loud ones after) and 1.3x the bands on either side (pitched, not a
    broadband hit; two voices striking together in two bands both count)"""
    import librosa, scipy.signal as ss, scipy.ndimage as nd
    hop = 128
    D = librosa.stft(drums, n_fft=1024, hop_length=hop)
    _, P = librosa.decompose.hpss(D, margin=(1.0, 3.0))
    A = np.abs(P)
    f = librosa.fft_frequencies(sr=sr, n_fft=1024)
    centres = 1000 * 2 ** (np.arange(-7, 8) / 3)       # (400 Hz .. 5 kHz)
    E = np.array([A[(f >= c * 2 ** -(1 / 6)) & (f < c * 2 ** (1 / 6))].sum(0) for c in centres])
    out = []
    for b in range(1, len(centres) - 1):
        e, side = E[b], np.maximum(E[b - 1], E[b + 1])
        local = nd.median_filter(e, int(sr / hop))
        pk, _ = ss.find_peaks(e, distance=int(0.09 * sr / hop), height=np.percentile(e, 99.5) * 0.01)
        hits = [p * hop / sr for p in pk if e[p] > 4 * local[p] and e[p] > 1.3 * side[p]]
        if len(hits) >= 4:
            out.append({'f': centres[b], 'hits': hits})
    return sorted(out, key=lambda v: v['hits'][0])


def plot(paths, until, cues, period, phase, png):
    import librosa, matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(len(paths), 1, figsize=(max(20, until * 0.45), 2.4 * len(paths)), sharex=True)
    for x, (n, p) in zip(ax, paths.items()):
        y, sr = librosa.load(p, sr=22050)
        M = librosa.amplitude_to_db(librosa.feature.melspectrogram(y=y, sr=sr, hop_length=512, n_mels=96) ** .5, ref=1.0)
        x.imshow(M, origin='lower', aspect='auto', extent=[0, len(y) / sr, 0, 96], cmap='magma', vmin=-50, vmax=20)
        x.set_ylabel(n)
        for k in range(int((until - phase) / period / 4) + 1):
            x.axvline(phase + 4 * k * period, color='w', alpha=.15, lw=.6)
        for c, v in cues.items():
            x.axvline(v, color='c', lw=1)
            if x is ax[0]:
                x.text(v, 98, c, color='k', fontsize=8, rotation=30, va='bottom')
    ax[-1].set_xticks(np.arange(0, until + 1, 2))
    plt.tight_layout(); plt.savefig(png, dpi=50)


def main():
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    a.add_argument('song'); a.add_argument('--until', type=float, default=70); a.add_argument('--out', default='cues-out')
    a.add_argument('--timeline', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'timeline.json'))
    o = a.parse_args()
    import librosa
    os.makedirs(o.out, exist_ok=True)
    wav = os.path.join(o.out, 'head.wav')
    decode(o.song, wav, o.until)
    paths = stems(wav, o.out)
    sr = 22050
    y = {n: librosa.load(p, sr=sr)[0] for n, p in paths.items()}
    period, phase = beats(y['drums'], sr)
    beat = lambda t: (t - phase) / period
    print(f'beats: {60 / period:.2f} BPM, beat k at {phase:.3f} + {period:.4f} k s (a bar: {4 * period:.3f} s)')
    print('\nstems (time, beat):')
    for n in paths:
        for t, kind, db in entries(y[n], sr):
            print(f'  {t:7.2f}  beat {beat(t):6.1f}  {n:7s} {kind} ({db:.0f} dB)')
    print('\nswells in the drums stem (start: 30 dB under the peak; peak; rung out: 20 dB under):')
    for s, p, e in swells(y['drums'], sr):
        print(f'  {s:6.2f} -> {p:6.2f} -> {e:6.2f}')
    print('\npitched percussive voices in the drums stem (third-octave bands, in order of their first hit):')
    for i, v in enumerate(voices(y['drums'], sr)):
        h = v['hits']
        print(f'  {i + 1}: ~{v["f"]:5.0f} Hz  first {h[0]:6.2f} (beat {beat(h[0]):5.1f}), {len(h)} hits, next {", ".join(f"{x:.2f}" for x in h[1:5])}')
    cues = {}
    if os.path.exists(o.timeline):
        cues = {k: v for k, v in json.load(open(o.timeline)).get('song', {}).get('cues', {}).items() if not k.startswith('_')}
        print(f'\ntimeline.json cues: ' + ', '.join(f'{k} {v} (beat {beat(v):.1f})' for k, v in cues.items()))
    plot(paths, o.until, cues, period, phase, os.path.join(o.out, 'cues.png'))
    print(f'\n{os.path.join(o.out, "cues.png")}: the stems with the cues (cyan) and the bars (white)')


if __name__ == '__main__':
    main()
