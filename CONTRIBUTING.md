# Contributing to PrismBurn

You can improve the simulator, test the recorder or check the photo fitter without a Blu-ray drive.

## Run the browser demo

```sh
python3 -m http.server 8000 --bind 127.0.0.1 --directory docs
```

Visit [localhost](http://127.0.0.1:8000/). Try the [original artwork](http://127.0.0.1:8000/?view=artwork) and [90° light view](http://127.0.0.1:8000/?sector=90). The static site uses local image decoding. Keep that path free of upload services.

## Run the Mac tests

Follow [setup](README.md#try-the-mac-studio-without-a-drive), then run `make test`. The tests use a simulated optical drive, synthetic camera images and a small temporary encode. Node enables the browser sampling test. For the upstream suite use `PYTHONPATH=vendor/rayink .venv/bin/python -m pytest vendor/rayink/tests -q`.

| If you are changing… | Start here | Check |
| --- | --- | --- |
| Lighting and colour | [Shared optical model](docs/optics.js), [spectrum generator](holodisx/spectrum.py) | Compare the same settings in the simulator and Mac studio. |
| Disc placement and proof | [Mac studio](web/app.js), [local service](holodisx/server.py) | Preview a template and an imported picture. |
| Photo calibration | [Camera sampling](web/scan.js), [spiral fit](holodisx/calibrate.py) | Run [calibration tests](tests/test_calibration.py). |
| Encoding | [Job generation](holodisx/encoder.py), [upstream version](vendor/rayink/UPSTREAM) | Check the [small encode](tests/test_studio.py) before a full build. |
| Recording | [Terminal recorder](holodisx/record.py), [drive](holodisx/drive.py), [macOS bridge](native/mac.c) | Exercise the [fake writer](tests/test_writer.py), including cancellation and failure paths. |

The internal Python package keeps its original name, `holodisx`, so existing commands and scripts keep working. The Mac launcher is `PrismBurn.command`. Use `Burn.command` only for physical recording.

## Share a result

The [drive report form](https://github.com/anshu4321/prismburn/issues/new?template=drive-report.yml) separates what the computer verified from what you saw under light. Check logs for personal paths, serial numbers and location metadata before sharing. Keep large disc images, caches and local job directories out of pull requests.

For a code change, describe what someone can now do, list the checks you ran and say whether you used a simulated drive or real media. Preserve the separate interactive confirmation for physical writes.
