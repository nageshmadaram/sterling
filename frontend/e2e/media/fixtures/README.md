# Continuity fixture

`continuity.webm` is an original, generated 30-second grey 160×90 video at
15 fps with a 440 Hz sine-wave track. It contains no outside assets or speech.
Tests play it muted in the existing Radio/TV media elements through material
changes and real zoom-menu interactions. This proves local
element continuity through material changes; it does not certify live HLS,
audible output, network recovery, PiP or real-device frame timing.

Reproduce with FFmpeg:

```sh
ffmpeg -f lavfi -i 'color=c=gray:s=160x90:r=15:d=30' \
  -f lavfi -i 'sine=frequency=440:sample_rate=8000:duration=30' \
  -c:v libvpx -b:v 20k -c:a libvorbis -b:a 16k -shortest continuity.webm
```
