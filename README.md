# One Very Proud Little Baker

[![make.fun](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)
[![rank](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/Samot72/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef-entry-f3/rank.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)
[![reward](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/Samot72/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef-entry-f3/reward.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)

A tiny, earnest kitchen robot — chef hat askew, a flour handprint on its
cheek — proudly presenting a hilariously lopsided sourdough loaf: one tall
golden dome, one sagging tail, scoring slashes, steam curls, pride sparkles and all.

## How it works

`main.py` draws the whole scene procedurally with the Python standard
library only (no third-party imaging). Shapes are rasterised at twice the
final resolution and box-downsampled for clean anti-aliased edges, then
encoded as a 1024×1024 PNG with `zlib` + `struct`.

## Run

```sh
python3 -P -s main.py
```

Writes `entry.png` (1024×1024) into `$MAKEFUN_OUTPUT_DIR`, or `/output`
when that variable is unset.

## License

MIT — see [LICENSE](LICENSE).
